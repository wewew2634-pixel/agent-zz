# =============================================================================
# SludgeAI Data Lakehouse - Schema Registry
# Schema Versioning, Evolution, Compatibility
# =============================================================================

import hashlib
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

from pyspark.sql.types import (
    StructType, StructField, StringType, DoubleType,
    TimestampType, IntegerType, BooleanType, ArrayType, MapType
)


# =============================================================================
# Types & Enums
# =============================================================================

class CompatibilityMode(Enum):
    """호환성 모드"""
    BACKWARD = "backward"           # 새 스키마가 이전 데이터 읽기 가능
    FORWARD = "forward"             # 이전 스키마가 새 데이터 읽기 가능
    FULL = "full"                   # 양방향 호환
    NONE = "none"                   # 호환성 체크 안함


class EvolutionType(Enum):
    """스키마 변경 유형"""
    COLUMN_ADDED = "column_added"
    COLUMN_REMOVED = "column_removed"
    COLUMN_RENAMED = "column_renamed"
    TYPE_CHANGED = "type_changed"
    NULLABLE_CHANGED = "nullable_changed"
    DEFAULT_ADDED = "default_added"


@dataclass
class SchemaVersion:
    """스키마 버전"""
    version: int
    schema: StructType
    fingerprint: str
    created_at: datetime
    description: str = ""
    is_active: bool = True
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SchemaEvolution:
    """스키마 변경 이력"""
    from_version: int
    to_version: int
    changes: List[Dict[str, Any]]
    migration_script: Optional[str] = None
    applied_at: Optional[datetime] = None


# =============================================================================
# Schema Registry
# =============================================================================

class SchemaRegistry:
    """스키마 레지스트리"""

    def __init__(self, storage_path: str = None):
        self.logger = logging.getLogger(__name__)
        self.storage_path = storage_path

        # 인메모리 저장소 (실제로는 외부 스토리지 사용)
        self._schemas: Dict[str, Dict[int, SchemaVersion]] = {}
        self._evolutions: Dict[str, List[SchemaEvolution]] = {}
        self._compatibility: Dict[str, CompatibilityMode] = {}

    # =========================================================================
    # Schema Registration
    # =========================================================================

    def register_schema(
        self,
        subject: str,
        schema: StructType,
        description: str = "",
        metadata: Dict[str, Any] = None
    ) -> SchemaVersion:
        """스키마 등록"""
        if subject not in self._schemas:
            self._schemas[subject] = {}
            self._evolutions[subject] = []
            self._compatibility[subject] = CompatibilityMode.BACKWARD

        # 버전 결정
        existing_versions = self._schemas[subject]
        new_version = max(existing_versions.keys(), default=0) + 1

        # 핑거프린트 생성
        fingerprint = self._compute_fingerprint(schema)

        # 중복 체크
        for ver, schema_ver in existing_versions.items():
            if schema_ver.fingerprint == fingerprint:
                self.logger.info(f"Schema already exists as version {ver}")
                return schema_ver

        # 호환성 체크
        if new_version > 1:
            prev_schema = existing_versions[new_version - 1].schema
            self._check_compatibility(subject, prev_schema, schema)

        # 스키마 버전 생성
        schema_version = SchemaVersion(
            version=new_version,
            schema=schema,
            fingerprint=fingerprint,
            created_at=datetime.now(),
            description=description,
            metadata=metadata or {}
        )

        self._schemas[subject][new_version] = schema_version

        # 변경 이력 기록
        if new_version > 1:
            evolution = self._compute_evolution(
                existing_versions[new_version - 1].schema,
                schema,
                new_version - 1,
                new_version
            )
            self._evolutions[subject].append(evolution)

        self.logger.info(f"Registered schema {subject} version {new_version}")
        return schema_version

    def get_schema(
        self,
        subject: str,
        version: int = None
    ) -> Optional[SchemaVersion]:
        """스키마 조회"""
        if subject not in self._schemas:
            return None

        if version is None:
            # 최신 버전
            version = max(self._schemas[subject].keys())

        return self._schemas[subject].get(version)

    def get_latest_schema(self, subject: str) -> Optional[SchemaVersion]:
        """최신 스키마 조회"""
        return self.get_schema(subject)

    def list_versions(self, subject: str) -> List[int]:
        """버전 목록"""
        if subject not in self._schemas:
            return []
        return sorted(self._schemas[subject].keys())

    def list_subjects(self) -> List[str]:
        """주제 목록"""
        return list(self._schemas.keys())

    # =========================================================================
    # Compatibility
    # =========================================================================

    def set_compatibility(self, subject: str, mode: CompatibilityMode):
        """호환성 모드 설정"""
        self._compatibility[subject] = mode

    def get_compatibility(self, subject: str) -> CompatibilityMode:
        """호환성 모드 조회"""
        return self._compatibility.get(subject, CompatibilityMode.BACKWARD)

    def check_compatibility(
        self,
        subject: str,
        new_schema: StructType
    ) -> Tuple[bool, List[str]]:
        """호환성 검사"""
        current = self.get_latest_schema(subject)
        if current is None:
            return True, []

        mode = self._compatibility.get(subject, CompatibilityMode.BACKWARD)
        return self._check_compatibility(subject, current.schema, new_schema, mode)

    def _check_compatibility(
        self,
        subject: str,
        old_schema: StructType,
        new_schema: StructType,
        mode: CompatibilityMode = None
    ) -> Tuple[bool, List[str]]:
        """호환성 상세 검사"""
        if mode is None:
            mode = self._compatibility.get(subject, CompatibilityMode.BACKWARD)

        if mode == CompatibilityMode.NONE:
            return True, []

        issues = []

        old_fields = {f.name: f for f in old_schema.fields}
        new_fields = {f.name: f for f in new_schema.fields}

        # BACKWARD: 새 스키마가 이전 데이터 읽기 가능
        if mode in [CompatibilityMode.BACKWARD, CompatibilityMode.FULL]:
            # 기존 필드 삭제 불가 (optional로 변경은 가능)
            for name, old_field in old_fields.items():
                if name not in new_fields:
                    issues.append(f"Field '{name}' was removed (backward incompatible)")
                else:
                    new_field = new_fields[name]
                    # 타입 변경 체크
                    if str(old_field.dataType) != str(new_field.dataType):
                        if not self._is_type_promotion(old_field.dataType, new_field.dataType):
                            issues.append(
                                f"Field '{name}' type changed from "
                                f"{old_field.dataType} to {new_field.dataType}"
                            )

        # FORWARD: 이전 스키마가 새 데이터 읽기 가능
        if mode in [CompatibilityMode.FORWARD, CompatibilityMode.FULL]:
            # 새 필드는 nullable이어야 함
            for name, new_field in new_fields.items():
                if name not in old_fields:
                    if not new_field.nullable:
                        issues.append(
                            f"New field '{name}' must be nullable (forward incompatible)"
                        )

        is_compatible = len(issues) == 0
        return is_compatible, issues

    def _is_type_promotion(self, old_type, new_type) -> bool:
        """타입 승격 가능 여부"""
        promotions = [
            (IntegerType, DoubleType),  # int -> double
            (StringType, StringType),   # string -> string
        ]

        for from_type, to_type in promotions:
            if isinstance(old_type, from_type) and isinstance(new_type, to_type):
                return True
        return False

    # =========================================================================
    # Schema Evolution
    # =========================================================================

    def _compute_evolution(
        self,
        old_schema: StructType,
        new_schema: StructType,
        from_version: int,
        to_version: int
    ) -> SchemaEvolution:
        """스키마 변경 계산"""
        changes = []

        old_fields = {f.name: f for f in old_schema.fields}
        new_fields = {f.name: f for f in new_schema.fields}

        # 추가된 필드
        for name in new_fields:
            if name not in old_fields:
                changes.append({
                    "type": EvolutionType.COLUMN_ADDED.value,
                    "column": name,
                    "data_type": str(new_fields[name].dataType),
                    "nullable": new_fields[name].nullable
                })

        # 삭제된 필드
        for name in old_fields:
            if name not in new_fields:
                changes.append({
                    "type": EvolutionType.COLUMN_REMOVED.value,
                    "column": name,
                    "data_type": str(old_fields[name].dataType)
                })

        # 변경된 필드
        for name in old_fields:
            if name in new_fields:
                old_f = old_fields[name]
                new_f = new_fields[name]

                if str(old_f.dataType) != str(new_f.dataType):
                    changes.append({
                        "type": EvolutionType.TYPE_CHANGED.value,
                        "column": name,
                        "old_type": str(old_f.dataType),
                        "new_type": str(new_f.dataType)
                    })

                if old_f.nullable != new_f.nullable:
                    changes.append({
                        "type": EvolutionType.NULLABLE_CHANGED.value,
                        "column": name,
                        "old_nullable": old_f.nullable,
                        "new_nullable": new_f.nullable
                    })

        return SchemaEvolution(
            from_version=from_version,
            to_version=to_version,
            changes=changes
        )

    def get_evolution_history(self, subject: str) -> List[SchemaEvolution]:
        """변경 이력 조회"""
        return self._evolutions.get(subject, [])

    def generate_migration_script(
        self,
        subject: str,
        from_version: int,
        to_version: int
    ) -> str:
        """마이그레이션 스크립트 생성"""
        evolutions = self._evolutions.get(subject, [])

        relevant = [
            e for e in evolutions
            if e.from_version >= from_version and e.to_version <= to_version
        ]

        script_lines = [
            f"-- Migration script for {subject}",
            f"-- From version {from_version} to {to_version}",
            ""
        ]

        for evolution in relevant:
            for change in evolution.changes:
                if change["type"] == EvolutionType.COLUMN_ADDED.value:
                    script_lines.append(
                        f"ALTER TABLE {subject} ADD COLUMN {change['column']} "
                        f"{change['data_type']}"
                        f"{' NOT NULL' if not change.get('nullable', True) else ''};"
                    )
                elif change["type"] == EvolutionType.COLUMN_REMOVED.value:
                    script_lines.append(
                        f"ALTER TABLE {subject} DROP COLUMN {change['column']};"
                    )
                elif change["type"] == EvolutionType.TYPE_CHANGED.value:
                    script_lines.append(
                        f"-- WARNING: Type change for {change['column']}: "
                        f"{change['old_type']} -> {change['new_type']}"
                    )

        return "\n".join(script_lines)

    # =========================================================================
    # Utilities
    # =========================================================================

    def _compute_fingerprint(self, schema: StructType) -> str:
        """스키마 핑거프린트 계산"""
        # 정규화된 스키마 문자열 생성
        normalized = self._normalize_schema(schema)
        return hashlib.md5(normalized.encode()).hexdigest()

    def _normalize_schema(self, schema: StructType) -> str:
        """스키마 정규화"""
        fields = []
        for field in sorted(schema.fields, key=lambda f: f.name):
            fields.append({
                "name": field.name,
                "type": str(field.dataType),
                "nullable": field.nullable
            })
        return json.dumps(fields, sort_keys=True)

    def schema_to_dict(self, schema: StructType) -> Dict:
        """스키마를 딕셔너리로 변환"""
        return {
            "type": "struct",
            "fields": [
                {
                    "name": f.name,
                    "type": str(f.dataType),
                    "nullable": f.nullable,
                    "metadata": dict(f.metadata) if f.metadata else {}
                }
                for f in schema.fields
            ]
        }

    def dict_to_schema(self, schema_dict: Dict) -> StructType:
        """딕셔너리를 스키마로 변환"""
        type_mapping = {
            "StringType": StringType(),
            "IntegerType": IntegerType(),
            "DoubleType": DoubleType(),
            "BooleanType": BooleanType(),
            "TimestampType": TimestampType()
        }

        fields = []
        for f in schema_dict["fields"]:
            data_type = type_mapping.get(f["type"], StringType())
            fields.append(StructField(f["name"], data_type, f["nullable"]))

        return StructType(fields)


# =============================================================================
# Schema Validator
# =============================================================================

class SchemaValidator:
    """스키마 유효성 검증기"""

    def __init__(self, registry: SchemaRegistry):
        self.registry = registry
        self.logger = logging.getLogger(__name__)

    def validate_dataframe(
        self,
        df,
        subject: str,
        version: int = None
    ) -> Tuple[bool, List[str]]:
        """DataFrame 스키마 검증"""
        expected = self.registry.get_schema(subject, version)
        if expected is None:
            return False, [f"Schema not found: {subject}"]

        actual_schema = df.schema
        expected_schema = expected.schema

        issues = []

        # 필드 존재 확인
        actual_fields = {f.name for f in actual_schema.fields}
        expected_fields = {f.name for f in expected_schema.fields}

        # 누락 필드
        missing = expected_fields - actual_fields
        for f in missing:
            issues.append(f"Missing field: {f}")

        # 추가 필드 (경고)
        extra = actual_fields - expected_fields
        for f in extra:
            issues.append(f"Unexpected field (warning): {f}")

        # 타입 검증
        for expected_field in expected_schema.fields:
            if expected_field.name in actual_fields:
                actual_field = actual_schema[expected_field.name]
                if str(actual_field.dataType) != str(expected_field.dataType):
                    issues.append(
                        f"Type mismatch for '{expected_field.name}': "
                        f"expected {expected_field.dataType}, "
                        f"got {actual_field.dataType}"
                    )

        is_valid = all("Missing" not in i and "mismatch" not in i for i in issues)
        return is_valid, issues


# =============================================================================
# Predefined Schemas
# =============================================================================

def initialize_sludgeai_schemas(registry: SchemaRegistry):
    """SludgeAI 스키마 초기화"""
    from .delta_manager import SludgeAISchemas

    # Bronze Layer
    registry.register_schema(
        "bronze.sensor_raw",
        SludgeAISchemas.SENSOR_RAW,
        "Raw sensor data from IoT devices"
    )

    registry.register_schema(
        "bronze.prediction_raw",
        SludgeAISchemas.PREDICTION_RAW,
        "Raw ML predictions"
    )

    registry.register_schema(
        "bronze.control_raw",
        SludgeAISchemas.CONTROL_RAW,
        "Raw control actions"
    )

    # Silver Layer
    registry.register_schema(
        "silver.sensor_cleaned",
        SludgeAISchemas.SENSOR_CLEANED,
        "Cleaned and validated sensor data"
    )

    # Gold Layer
    registry.register_schema(
        "gold.features",
        SludgeAISchemas.FEATURES,
        "Feature store for ML training"
    )

    registry.register_schema(
        "gold.metrics_hourly",
        SludgeAISchemas.METRICS_HOURLY,
        "Hourly aggregated metrics"
    )

    # 호환성 모드 설정
    registry.set_compatibility("bronze.sensor_raw", CompatibilityMode.BACKWARD)
    registry.set_compatibility("silver.sensor_cleaned", CompatibilityMode.FULL)
    registry.set_compatibility("gold.features", CompatibilityMode.BACKWARD)

    return registry
