# =============================================================================
# SludgeAI Data Lakehouse - Data Quality Module
# Validation, Profiling, Anomaly Detection
# =============================================================================

import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import StructType


# =============================================================================
# Types & Enums
# =============================================================================

class QualityCheckType(Enum):
    """품질 검사 유형"""
    COMPLETENESS = "completeness"      # NULL 값
    UNIQUENESS = "uniqueness"          # 중복
    VALIDITY = "validity"              # 범위/형식
    CONSISTENCY = "consistency"        # 일관성
    TIMELINESS = "timeliness"          # 시간
    ACCURACY = "accuracy"              # 정확도


class SeverityLevel(Enum):
    """심각도"""
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


@dataclass
class QualityRule:
    """품질 규칙"""
    name: str
    check_type: QualityCheckType
    column: Optional[str] = None
    condition: Optional[str] = None
    threshold: float = 0.0
    severity: SeverityLevel = SeverityLevel.WARNING
    description: str = ""


@dataclass
class QualityCheckResult:
    """품질 검사 결과"""
    rule_name: str
    check_type: QualityCheckType
    passed: bool
    actual_value: float
    threshold: float
    severity: SeverityLevel
    details: Dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class DataProfile:
    """데이터 프로파일"""
    table_name: str
    row_count: int
    column_count: int
    columns: List[Dict[str, Any]]
    profile_timestamp: datetime = field(default_factory=datetime.now)


# =============================================================================
# Data Quality Engine
# =============================================================================

class DataQualityEngine:
    """데이터 품질 엔진"""

    def __init__(self, spark: SparkSession):
        self.spark = spark
        self.logger = logging.getLogger(__name__)
        self.rules: Dict[str, List[QualityRule]] = {}

    def register_rules(self, table_name: str, rules: List[QualityRule]):
        """규칙 등록"""
        self.rules[table_name] = rules
        self.logger.info(f"Registered {len(rules)} rules for {table_name}")

    def run_checks(
        self,
        df: DataFrame,
        table_name: str
    ) -> List[QualityCheckResult]:
        """품질 검사 실행"""
        results = []
        rules = self.rules.get(table_name, [])

        for rule in rules:
            try:
                result = self._execute_rule(df, rule)
                results.append(result)
            except Exception as e:
                self.logger.error(f"Failed to execute rule {rule.name}: {e}")
                results.append(QualityCheckResult(
                    rule_name=rule.name,
                    check_type=rule.check_type,
                    passed=False,
                    actual_value=0.0,
                    threshold=rule.threshold,
                    severity=SeverityLevel.ERROR,
                    details={"error": str(e)}
                ))

        return results

    def _execute_rule(self, df: DataFrame, rule: QualityRule) -> QualityCheckResult:
        """규칙 실행"""
        if rule.check_type == QualityCheckType.COMPLETENESS:
            return self._check_completeness(df, rule)
        elif rule.check_type == QualityCheckType.UNIQUENESS:
            return self._check_uniqueness(df, rule)
        elif rule.check_type == QualityCheckType.VALIDITY:
            return self._check_validity(df, rule)
        elif rule.check_type == QualityCheckType.CONSISTENCY:
            return self._check_consistency(df, rule)
        elif rule.check_type == QualityCheckType.TIMELINESS:
            return self._check_timeliness(df, rule)
        else:
            raise ValueError(f"Unknown check type: {rule.check_type}")

    def _check_completeness(
        self,
        df: DataFrame,
        rule: QualityRule
    ) -> QualityCheckResult:
        """완전성 검사 (NULL 비율)"""
        total = df.count()
        if total == 0:
            return QualityCheckResult(
                rule_name=rule.name,
                check_type=rule.check_type,
                passed=True,
                actual_value=1.0,
                threshold=rule.threshold,
                severity=rule.severity,
                details={"total_rows": 0, "null_count": 0}
            )

        null_count = df.filter(F.col(rule.column).isNull()).count()
        completeness = 1 - (null_count / total)

        return QualityCheckResult(
            rule_name=rule.name,
            check_type=rule.check_type,
            passed=completeness >= rule.threshold,
            actual_value=completeness,
            threshold=rule.threshold,
            severity=rule.severity,
            details={
                "total_rows": total,
                "null_count": null_count,
                "column": rule.column
            }
        )

    def _check_uniqueness(
        self,
        df: DataFrame,
        rule: QualityRule
    ) -> QualityCheckResult:
        """유일성 검사 (중복 비율)"""
        total = df.count()
        if total == 0:
            return QualityCheckResult(
                rule_name=rule.name,
                check_type=rule.check_type,
                passed=True,
                actual_value=1.0,
                threshold=rule.threshold,
                severity=rule.severity
            )

        distinct_count = df.select(rule.column).distinct().count()
        uniqueness = distinct_count / total

        duplicate_count = total - distinct_count

        return QualityCheckResult(
            rule_name=rule.name,
            check_type=rule.check_type,
            passed=uniqueness >= rule.threshold,
            actual_value=uniqueness,
            threshold=rule.threshold,
            severity=rule.severity,
            details={
                "total_rows": total,
                "distinct_count": distinct_count,
                "duplicate_count": duplicate_count,
                "column": rule.column
            }
        )

    def _check_validity(
        self,
        df: DataFrame,
        rule: QualityRule
    ) -> QualityCheckResult:
        """유효성 검사 (조건 충족 비율)"""
        total = df.count()
        if total == 0:
            return QualityCheckResult(
                rule_name=rule.name,
                check_type=rule.check_type,
                passed=True,
                actual_value=1.0,
                threshold=rule.threshold,
                severity=rule.severity
            )

        valid_count = df.filter(rule.condition).count()
        validity = valid_count / total

        return QualityCheckResult(
            rule_name=rule.name,
            check_type=rule.check_type,
            passed=validity >= rule.threshold,
            actual_value=validity,
            threshold=rule.threshold,
            severity=rule.severity,
            details={
                "total_rows": total,
                "valid_count": valid_count,
                "invalid_count": total - valid_count,
                "condition": rule.condition
            }
        )

    def _check_consistency(
        self,
        df: DataFrame,
        rule: QualityRule
    ) -> QualityCheckResult:
        """일관성 검사"""
        total = df.count()
        if total == 0:
            return QualityCheckResult(
                rule_name=rule.name,
                check_type=rule.check_type,
                passed=True,
                actual_value=1.0,
                threshold=rule.threshold,
                severity=rule.severity
            )

        # 조건 평가
        consistent_count = df.filter(rule.condition).count()
        consistency = consistent_count / total

        return QualityCheckResult(
            rule_name=rule.name,
            check_type=rule.check_type,
            passed=consistency >= rule.threshold,
            actual_value=consistency,
            threshold=rule.threshold,
            severity=rule.severity,
            details={
                "total_rows": total,
                "consistent_count": consistent_count,
                "condition": rule.condition
            }
        )

    def _check_timeliness(
        self,
        df: DataFrame,
        rule: QualityRule
    ) -> QualityCheckResult:
        """적시성 검사 (데이터 신선도)"""
        # 최신 타임스탬프 확인
        max_timestamp = df.agg(F.max(rule.column)).collect()[0][0]

        if max_timestamp is None:
            return QualityCheckResult(
                rule_name=rule.name,
                check_type=rule.check_type,
                passed=False,
                actual_value=0.0,
                threshold=rule.threshold,
                severity=rule.severity,
                details={"error": "No timestamp data"}
            )

        # 시간 차이 계산 (시간 단위)
        from datetime import datetime
        now = datetime.now()
        age_hours = (now - max_timestamp).total_seconds() / 3600

        # threshold는 최대 허용 시간 (hours)
        is_fresh = age_hours <= rule.threshold

        return QualityCheckResult(
            rule_name=rule.name,
            check_type=rule.check_type,
            passed=is_fresh,
            actual_value=age_hours,
            threshold=rule.threshold,
            severity=rule.severity,
            details={
                "max_timestamp": str(max_timestamp),
                "age_hours": age_hours,
                "column": rule.column
            }
        )


# =============================================================================
# Data Profiler
# =============================================================================

class DataProfiler:
    """데이터 프로파일러"""

    def __init__(self, spark: SparkSession):
        self.spark = spark
        self.logger = logging.getLogger(__name__)

    def profile(self, df: DataFrame, table_name: str) -> DataProfile:
        """데이터 프로파일 생성"""
        columns = []

        for col_name in df.columns:
            col_profile = self._profile_column(df, col_name)
            columns.append(col_profile)

        return DataProfile(
            table_name=table_name,
            row_count=df.count(),
            column_count=len(df.columns),
            columns=columns
        )

    def _profile_column(self, df: DataFrame, col_name: str) -> Dict[str, Any]:
        """컬럼 프로파일"""
        col_type = str(df.schema[col_name].dataType)
        total = df.count()

        profile = {
            "name": col_name,
            "type": col_type,
            "null_count": df.filter(F.col(col_name).isNull()).count(),
            "distinct_count": df.select(col_name).distinct().count()
        }

        profile["null_ratio"] = profile["null_count"] / total if total > 0 else 0

        # 숫자형 컬럼 통계
        if col_type in ["IntegerType", "LongType", "DoubleType", "FloatType"]:
            stats = df.agg(
                F.min(col_name).alias("min"),
                F.max(col_name).alias("max"),
                F.mean(col_name).alias("mean"),
                F.stddev(col_name).alias("stddev"),
                F.expr(f"percentile_approx({col_name}, 0.25)").alias("q1"),
                F.expr(f"percentile_approx({col_name}, 0.50)").alias("median"),
                F.expr(f"percentile_approx({col_name}, 0.75)").alias("q3")
            ).collect()[0]

            profile.update({
                "min": stats.min,
                "max": stats.max,
                "mean": stats.mean,
                "stddev": stats.stddev,
                "q1": stats.q1,
                "median": stats.median,
                "q3": stats.q3
            })

        # 문자열 컬럼 통계
        elif col_type == "StringType":
            length_stats = df.withColumn("_len", F.length(col_name)).agg(
                F.min("_len").alias("min_length"),
                F.max("_len").alias("max_length"),
                F.mean("_len").alias("avg_length")
            ).collect()[0]

            profile.update({
                "min_length": length_stats.min_length,
                "max_length": length_stats.max_length,
                "avg_length": length_stats.avg_length
            })

            # Top values
            top_values = df.groupBy(col_name) \
                .count() \
                .orderBy(F.desc("count")) \
                .limit(10) \
                .collect()

            profile["top_values"] = [
                {"value": row[col_name], "count": row["count"]}
                for row in top_values
            ]

        return profile


# =============================================================================
# Quality Report Generator
# =============================================================================

class QualityReportGenerator:
    """품질 리포트 생성기"""

    def __init__(self):
        self.logger = logging.getLogger(__name__)

    def generate_report(
        self,
        results: List[QualityCheckResult],
        profile: Optional[DataProfile] = None
    ) -> Dict[str, Any]:
        """품질 리포트 생성"""
        passed = sum(1 for r in results if r.passed)
        failed = len(results) - passed

        report = {
            "summary": {
                "total_checks": len(results),
                "passed": passed,
                "failed": failed,
                "pass_rate": passed / len(results) if results else 0,
                "timestamp": datetime.now().isoformat()
            },
            "severity_counts": self._count_by_severity(results),
            "check_type_summary": self._summarize_by_type(results),
            "failed_checks": [
                {
                    "rule_name": r.rule_name,
                    "check_type": r.check_type.value,
                    "actual_value": r.actual_value,
                    "threshold": r.threshold,
                    "severity": r.severity.value,
                    "details": r.details
                }
                for r in results if not r.passed
            ],
            "all_checks": [
                {
                    "rule_name": r.rule_name,
                    "check_type": r.check_type.value,
                    "passed": r.passed,
                    "actual_value": r.actual_value,
                    "threshold": r.threshold,
                    "severity": r.severity.value
                }
                for r in results
            ]
        }

        if profile:
            report["profile"] = {
                "table_name": profile.table_name,
                "row_count": profile.row_count,
                "column_count": profile.column_count,
                "columns": profile.columns
            }

        return report

    def _count_by_severity(
        self,
        results: List[QualityCheckResult]
    ) -> Dict[str, int]:
        """심각도별 카운트"""
        counts = {s.value: 0 for s in SeverityLevel}
        for r in results:
            if not r.passed:
                counts[r.severity.value] += 1
        return counts

    def _summarize_by_type(
        self,
        results: List[QualityCheckResult]
    ) -> Dict[str, Dict]:
        """검사 유형별 요약"""
        summary = {}
        for check_type in QualityCheckType:
            type_results = [r for r in results if r.check_type == check_type]
            if type_results:
                passed = sum(1 for r in type_results if r.passed)
                summary[check_type.value] = {
                    "total": len(type_results),
                    "passed": passed,
                    "failed": len(type_results) - passed
                }
        return summary


# =============================================================================
# Predefined Quality Rules
# =============================================================================

class SludgeAIQualityRules:
    """SludgeAI 품질 규칙 세트"""

    @staticmethod
    def sensor_raw_rules() -> List[QualityRule]:
        """Bronze 센서 데이터 규칙"""
        return [
            QualityRule(
                name="sensor_id_completeness",
                check_type=QualityCheckType.COMPLETENESS,
                column="sensor_id",
                threshold=1.0,
                severity=SeverityLevel.CRITICAL,
                description="sensor_id must not be null"
            ),
            QualityRule(
                name="timestamp_completeness",
                check_type=QualityCheckType.COMPLETENESS,
                column="timestamp",
                threshold=1.0,
                severity=SeverityLevel.CRITICAL,
                description="timestamp must not be null"
            ),
            QualityRule(
                name="value_validity",
                check_type=QualityCheckType.VALIDITY,
                condition="value >= 0 AND value <= 1000",
                threshold=0.95,
                severity=SeverityLevel.WARNING,
                description="95% of values should be within valid range"
            ),
            QualityRule(
                name="quality_validity",
                check_type=QualityCheckType.VALIDITY,
                condition="quality >= 0 AND quality <= 100",
                threshold=1.0,
                severity=SeverityLevel.ERROR,
                description="quality score must be 0-100"
            ),
            QualityRule(
                name="data_freshness",
                check_type=QualityCheckType.TIMELINESS,
                column="timestamp",
                threshold=1.0,  # 1시간 이내
                severity=SeverityLevel.WARNING,
                description="Data should be within last hour"
            ),
            QualityRule(
                name="event_id_uniqueness",
                check_type=QualityCheckType.UNIQUENESS,
                column="event_id",
                threshold=1.0,
                severity=SeverityLevel.CRITICAL,
                description="event_id must be unique"
            )
        ]

    @staticmethod
    def prediction_rules() -> List[QualityRule]:
        """예측 데이터 규칙"""
        return [
            QualityRule(
                name="prediction_id_uniqueness",
                check_type=QualityCheckType.UNIQUENESS,
                column="prediction_id",
                threshold=1.0,
                severity=SeverityLevel.CRITICAL
            ),
            QualityRule(
                name="confidence_validity",
                check_type=QualityCheckType.VALIDITY,
                condition="confidence >= 0 AND confidence <= 1",
                threshold=1.0,
                severity=SeverityLevel.ERROR
            ),
            QualityRule(
                name="moisture_prediction_validity",
                check_type=QualityCheckType.VALIDITY,
                condition="prediction_value >= 0 AND prediction_value <= 100",
                threshold=0.99,
                severity=SeverityLevel.WARNING
            ),
            QualityRule(
                name="latency_validity",
                check_type=QualityCheckType.VALIDITY,
                condition="latency_ms >= 0 AND latency_ms <= 10000",
                threshold=0.99,
                severity=SeverityLevel.WARNING
            )
        ]

    @staticmethod
    def control_rules() -> List[QualityRule]:
        """제어 데이터 규칙"""
        return [
            QualityRule(
                name="action_id_uniqueness",
                check_type=QualityCheckType.UNIQUENESS,
                column="action_id",
                threshold=1.0,
                severity=SeverityLevel.CRITICAL
            ),
            QualityRule(
                name="action_type_validity",
                check_type=QualityCheckType.VALIDITY,
                condition="action_type IN ('temperature', 'airflow', 'speed', 'emergency')",
                threshold=1.0,
                severity=SeverityLevel.ERROR
            ),
            QualityRule(
                name="source_validity",
                check_type=QualityCheckType.VALIDITY,
                condition="source IN ('manual', 'auto', 'rl', 'pid')",
                threshold=1.0,
                severity=SeverityLevel.ERROR
            )
        ]
