# =============================================================================
# SludgeAI FinOps - Cloud Cost Optimization Engine
# Cost Analysis, Spot Instance Management, Resource Right-sizing
# =============================================================================

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple

import boto3
from botocore.exceptions import ClientError


# =============================================================================
# Configuration
# =============================================================================

class CloudProvider(Enum):
    """클라우드 공급자"""
    AWS = "aws"
    GCP = "gcp"
    AZURE = "azure"


class ResourceType(Enum):
    """리소스 유형"""
    COMPUTE = "compute"
    STORAGE = "storage"
    DATABASE = "database"
    NETWORK = "network"
    ML = "ml"
    KUBERNETES = "kubernetes"


@dataclass
class FinOpsConfig:
    """FinOps 설정"""
    # AWS 설정
    aws_region: str = "ap-northeast-2"

    # 비용 임계값
    daily_budget_usd: float = 100.0
    monthly_budget_usd: float = 3000.0
    alert_threshold_percent: float = 80.0

    # 스팟 인스턴스 설정
    spot_max_price_percent: float = 70.0  # On-Demand 대비 최대 %
    spot_interruption_behavior: str = "terminate"

    # 리소스 최적화
    idle_threshold_percent: float = 10.0
    idle_duration_hours: int = 24
    rightsizing_threshold_percent: float = 40.0

    # 예약 인스턴스
    ri_recommendation_lookback_days: int = 30
    ri_min_utilization_percent: float = 80.0


@dataclass
class CostReport:
    """비용 리포트"""
    period_start: datetime
    period_end: datetime
    total_cost: float
    by_service: Dict[str, float]
    by_resource_type: Dict[str, float]
    by_tag: Dict[str, float]
    forecast_month_end: float
    savings_opportunities: List[Dict]


@dataclass
class SpotInstanceConfig:
    """스팟 인스턴스 설정"""
    instance_type: str
    max_price: float
    availability_zones: List[str]
    capacity_rebalance: bool = True
    interruption_handler: Optional[Callable] = None


# =============================================================================
# Cost Analyzer
# =============================================================================

class CostAnalyzer:
    """비용 분석기"""

    def __init__(self, config: FinOpsConfig = None):
        self.config = config or FinOpsConfig()
        self.logger = logging.getLogger(__name__)

        # AWS 클라이언트
        self.ce_client = boto3.client('ce', region_name=self.config.aws_region)
        self.cw_client = boto3.client('cloudwatch', region_name=self.config.aws_region)

    def get_cost_and_usage(
        self,
        start_date: datetime,
        end_date: datetime,
        granularity: str = "DAILY",
        group_by: List[str] = None
    ) -> Dict:
        """비용 및 사용량 조회"""
        group_by = group_by or ["SERVICE"]

        try:
            response = self.ce_client.get_cost_and_usage(
                TimePeriod={
                    'Start': start_date.strftime('%Y-%m-%d'),
                    'End': end_date.strftime('%Y-%m-%d')
                },
                Granularity=granularity,
                Metrics=['UnblendedCost', 'UsageQuantity'],
                GroupBy=[
                    {'Type': 'DIMENSION', 'Key': dim}
                    for dim in group_by
                ],
                Filter={
                    'Tags': {
                        'Key': 'Project',
                        'Values': ['SludgeAI']
                    }
                }
            )

            return self._parse_cost_response(response)

        except ClientError as e:
            self.logger.error(f"Failed to get cost data: {e}")
            return {}

    def _parse_cost_response(self, response: Dict) -> Dict:
        """비용 응답 파싱"""
        results = []

        for result in response.get('ResultsByTime', []):
            period = result['TimePeriod']
            groups = result.get('Groups', [])

            for group in groups:
                results.append({
                    'start': period['Start'],
                    'end': period['End'],
                    'keys': group['Keys'],
                    'cost': float(group['Metrics']['UnblendedCost']['Amount']),
                    'unit': group['Metrics']['UnblendedCost']['Unit']
                })

        return {'results': results, 'total': sum(r['cost'] for r in results)}

    def get_cost_forecast(
        self,
        start_date: datetime,
        end_date: datetime,
        metric: str = "UNBLENDED_COST"
    ) -> Dict:
        """비용 예측"""
        try:
            response = self.ce_client.get_cost_forecast(
                TimePeriod={
                    'Start': start_date.strftime('%Y-%m-%d'),
                    'End': end_date.strftime('%Y-%m-%d')
                },
                Metric=metric,
                Granularity='MONTHLY',
                Filter={
                    'Tags': {
                        'Key': 'Project',
                        'Values': ['SludgeAI']
                    }
                }
            )

            return {
                'total': float(response['Total']['Amount']),
                'unit': response['Total']['Unit'],
                'forecast_by_time': response.get('ForecastResultsByTime', [])
            }

        except ClientError as e:
            self.logger.error(f"Failed to get forecast: {e}")
            return {}

    def get_savings_plans_recommendations(self) -> List[Dict]:
        """Savings Plans 권장사항"""
        try:
            response = self.ce_client.get_savings_plans_purchase_recommendation(
                LookbackPeriodInDays='THIRTY_DAYS',
                TermInYears='ONE_YEAR',
                PaymentOption='NO_UPFRONT',
                SavingsPlansType='COMPUTE_SP'
            )

            recommendations = []
            for rec in response.get('SavingsPlansPurchaseRecommendationDetails', []):
                recommendations.append({
                    'instance_family': rec.get('InstanceFamily'),
                    'hourly_commitment': float(rec.get('HourlyCommitment', 0)),
                    'estimated_savings_percent': float(rec.get('EstimatedSavingsPercentage', 0)),
                    'estimated_monthly_savings': float(rec.get('EstimatedMonthlySavingsAmount', 0)),
                    'upfront_cost': float(rec.get('UpfrontCost', 0))
                })

            return recommendations

        except ClientError as e:
            self.logger.error(f"Failed to get savings recommendations: {e}")
            return []

    def generate_cost_report(
        self,
        period_days: int = 30
    ) -> CostReport:
        """비용 리포트 생성"""
        end_date = datetime.now()
        start_date = end_date - timedelta(days=period_days)

        # 서비스별 비용
        by_service_data = self.get_cost_and_usage(
            start_date, end_date,
            granularity="MONTHLY",
            group_by=["SERVICE"]
        )
        by_service = {
            r['keys'][0]: r['cost']
            for r in by_service_data.get('results', [])
        }

        # 리소스 유형별 비용
        by_resource_data = self.get_cost_and_usage(
            start_date, end_date,
            granularity="MONTHLY",
            group_by=["USAGE_TYPE"]
        )
        by_resource = {}
        for r in by_resource_data.get('results', []):
            usage_type = r['keys'][0]
            if 'EC2' in usage_type:
                key = 'compute'
            elif 'S3' in usage_type:
                key = 'storage'
            elif 'RDS' in usage_type:
                key = 'database'
            else:
                key = 'other'
            by_resource[key] = by_resource.get(key, 0) + r['cost']

        # 예측
        forecast = self.get_cost_forecast(
            datetime.now(),
            datetime.now().replace(day=1) + timedelta(days=32)
        )

        # 절감 기회
        savings = self.get_savings_plans_recommendations()

        return CostReport(
            period_start=start_date,
            period_end=end_date,
            total_cost=by_service_data.get('total', 0),
            by_service=by_service,
            by_resource_type=by_resource,
            by_tag={},
            forecast_month_end=forecast.get('total', 0),
            savings_opportunities=savings
        )


# =============================================================================
# Spot Instance Manager
# =============================================================================

class SpotInstanceManager:
    """스팟 인스턴스 관리자"""

    def __init__(self, config: FinOpsConfig = None):
        self.config = config or FinOpsConfig()
        self.logger = logging.getLogger(__name__)

        self.ec2_client = boto3.client('ec2', region_name=self.config.aws_region)
        self.autoscaling_client = boto3.client('autoscaling', region_name=self.config.aws_region)

    def get_spot_price_history(
        self,
        instance_types: List[str],
        hours: int = 24
    ) -> Dict[str, List[Dict]]:
        """스팟 가격 히스토리"""
        try:
            response = self.ec2_client.describe_spot_price_history(
                InstanceTypes=instance_types,
                ProductDescriptions=['Linux/UNIX'],
                StartTime=datetime.now() - timedelta(hours=hours),
                EndTime=datetime.now()
            )

            prices = {}
            for item in response['SpotPriceHistory']:
                instance_type = item['InstanceType']
                if instance_type not in prices:
                    prices[instance_type] = []
                prices[instance_type].append({
                    'timestamp': item['Timestamp'],
                    'price': float(item['SpotPrice']),
                    'az': item['AvailabilityZone']
                })

            return prices

        except ClientError as e:
            self.logger.error(f"Failed to get spot price history: {e}")
            return {}

    def get_spot_savings(self, instance_type: str) -> Dict:
        """스팟 절감률 계산"""
        # On-Demand 가격 조회
        try:
            pricing_client = boto3.client('pricing', region_name='us-east-1')

            response = pricing_client.get_products(
                ServiceCode='AmazonEC2',
                Filters=[
                    {'Type': 'TERM_MATCH', 'Field': 'instanceType', 'Value': instance_type},
                    {'Type': 'TERM_MATCH', 'Field': 'location', 'Value': 'Asia Pacific (Seoul)'},
                    {'Type': 'TERM_MATCH', 'Field': 'operatingSystem', 'Value': 'Linux'},
                    {'Type': 'TERM_MATCH', 'Field': 'tenancy', 'Value': 'shared'},
                ],
                MaxResults=1
            )

            if response['PriceList']:
                import json
                price_data = json.loads(response['PriceList'][0])
                on_demand_price = self._extract_on_demand_price(price_data)
            else:
                on_demand_price = 0

            # 스팟 가격 조회
            spot_prices = self.get_spot_price_history([instance_type], hours=1)
            if spot_prices.get(instance_type):
                current_spot = min(p['price'] for p in spot_prices[instance_type])
            else:
                current_spot = 0

            savings_percent = (
                (on_demand_price - current_spot) / on_demand_price * 100
                if on_demand_price > 0 else 0
            )

            return {
                'instance_type': instance_type,
                'on_demand_price': on_demand_price,
                'spot_price': current_spot,
                'savings_percent': savings_percent
            }

        except Exception as e:
            self.logger.error(f"Failed to calculate spot savings: {e}")
            return {}

    def _extract_on_demand_price(self, price_data: Dict) -> float:
        """On-Demand 가격 추출"""
        terms = price_data.get('terms', {}).get('OnDemand', {})
        for term in terms.values():
            for dimension in term.get('priceDimensions', {}).values():
                return float(dimension.get('pricePerUnit', {}).get('USD', 0))
        return 0

    def create_spot_fleet(
        self,
        config: SpotInstanceConfig,
        target_capacity: int,
        fleet_name: str
    ) -> str:
        """스팟 플릿 생성"""
        launch_specs = []

        for az in config.availability_zones:
            launch_specs.append({
                'InstanceType': config.instance_type,
                'SubnetId': self._get_subnet_for_az(az),
                'ImageId': self._get_latest_ami(),
                'KeyName': 'sludge-ai-key',
                'SecurityGroups': [{'GroupId': 'sg-sludgeai'}],
                'TagSpecifications': [{
                    'ResourceType': 'instance',
                    'Tags': [
                        {'Key': 'Project', 'Value': 'SludgeAI'},
                        {'Key': 'SpotFleet', 'Value': fleet_name}
                    ]
                }]
            })

        try:
            response = self.ec2_client.request_spot_fleet(
                SpotFleetRequestConfig={
                    'IamFleetRole': 'arn:aws:iam::ACCOUNT:role/aws-ec2-spot-fleet-role',
                    'TargetCapacity': target_capacity,
                    'SpotPrice': str(config.max_price),
                    'AllocationStrategy': 'capacityOptimized',
                    'InstanceInterruptionBehavior': self.config.spot_interruption_behavior,
                    'LaunchSpecifications': launch_specs,
                    'ReplaceUnhealthyInstances': True,
                    'Type': 'maintain'
                }
            )

            fleet_id = response['SpotFleetRequestId']
            self.logger.info(f"Created Spot Fleet: {fleet_id}")
            return fleet_id

        except ClientError as e:
            self.logger.error(f"Failed to create spot fleet: {e}")
            raise

    def _get_subnet_for_az(self, az: str) -> str:
        """AZ별 서브넷 ID"""
        # 실제로는 VPC 구성에서 조회
        subnet_map = {
            'ap-northeast-2a': 'subnet-xxx1',
            'ap-northeast-2b': 'subnet-xxx2',
            'ap-northeast-2c': 'subnet-xxx3'
        }
        return subnet_map.get(az, '')

    def _get_latest_ami(self) -> str:
        """최신 AMI 조회"""
        response = self.ec2_client.describe_images(
            Filters=[
                {'Name': 'name', 'Values': ['sludge-ai-*']},
                {'Name': 'state', 'Values': ['available']}
            ],
            Owners=['self']
        )

        images = sorted(
            response['Images'],
            key=lambda x: x['CreationDate'],
            reverse=True
        )

        return images[0]['ImageId'] if images else ''

    def setup_interruption_handler(self):
        """인터럽션 핸들러 설정 (EventBridge)"""
        events_client = boto3.client('events', region_name=self.config.aws_region)
        lambda_client = boto3.client('lambda', region_name=self.config.aws_region)

        # EventBridge 규칙
        rule_name = 'sludgeai-spot-interruption'

        try:
            events_client.put_rule(
                Name=rule_name,
                EventPattern='''{
                    "source": ["aws.ec2"],
                    "detail-type": ["EC2 Spot Instance Interruption Warning"]
                }''',
                State='ENABLED',
                Description='SludgeAI Spot Instance Interruption Handler'
            )

            # Lambda 타겟 추가
            events_client.put_targets(
                Rule=rule_name,
                Targets=[{
                    'Id': 'spot-handler',
                    'Arn': f'arn:aws:lambda:{self.config.aws_region}:ACCOUNT:function:sludgeai-spot-handler'
                }]
            )

            self.logger.info("Spot interruption handler configured")

        except ClientError as e:
            self.logger.error(f"Failed to setup interruption handler: {e}")


# =============================================================================
# Resource Right-sizer
# =============================================================================

class ResourceRightSizer:
    """리소스 적정화"""

    def __init__(self, config: FinOpsConfig = None):
        self.config = config or FinOpsConfig()
        self.logger = logging.getLogger(__name__)

        self.cw_client = boto3.client('cloudwatch', region_name=self.config.aws_region)
        self.ec2_client = boto3.client('ec2', region_name=self.config.aws_region)

    def analyze_instance_utilization(
        self,
        instance_id: str,
        days: int = 14
    ) -> Dict:
        """인스턴스 사용률 분석"""
        end_time = datetime.now()
        start_time = end_time - timedelta(days=days)

        metrics = ['CPUUtilization', 'NetworkIn', 'NetworkOut']
        results = {}

        for metric in metrics:
            try:
                response = self.cw_client.get_metric_statistics(
                    Namespace='AWS/EC2',
                    MetricName=metric,
                    Dimensions=[
                        {'Name': 'InstanceId', 'Value': instance_id}
                    ],
                    StartTime=start_time,
                    EndTime=end_time,
                    Period=3600,  # 1시간
                    Statistics=['Average', 'Maximum', 'Minimum']
                )

                datapoints = response['Datapoints']
                if datapoints:
                    results[metric] = {
                        'average': sum(d['Average'] for d in datapoints) / len(datapoints),
                        'max': max(d['Maximum'] for d in datapoints),
                        'min': min(d['Minimum'] for d in datapoints)
                    }

            except ClientError as e:
                self.logger.error(f"Failed to get metrics for {instance_id}: {e}")

        return results

    def get_rightsizing_recommendations(self) -> List[Dict]:
        """적정화 권장사항"""
        recommendations = []

        # 프로젝트 인스턴스 조회
        instances = self.ec2_client.describe_instances(
            Filters=[
                {'Name': 'tag:Project', 'Values': ['SludgeAI']},
                {'Name': 'instance-state-name', 'Values': ['running']}
            ]
        )

        for reservation in instances['Reservations']:
            for instance in reservation['Instances']:
                instance_id = instance['InstanceId']
                instance_type = instance['InstanceType']

                utilization = self.analyze_instance_utilization(instance_id)

                if utilization.get('CPUUtilization', {}).get('average', 100) < self.config.rightsizing_threshold_percent:
                    # 다운사이징 권장
                    recommended_type = self._get_smaller_instance_type(instance_type)

                    if recommended_type:
                        savings = self._estimate_savings(instance_type, recommended_type)
                        recommendations.append({
                            'instance_id': instance_id,
                            'current_type': instance_type,
                            'recommended_type': recommended_type,
                            'current_cpu_avg': utilization['CPUUtilization']['average'],
                            'estimated_monthly_savings': savings,
                            'action': 'downsize'
                        })

        return recommendations

    def _get_smaller_instance_type(self, current_type: str) -> Optional[str]:
        """더 작은 인스턴스 타입 추천"""
        # 인스턴스 패밀리 및 사이즈 매핑
        size_order = ['nano', 'micro', 'small', 'medium', 'large', 'xlarge', '2xlarge', '4xlarge', '8xlarge']

        parts = current_type.split('.')
        if len(parts) != 2:
            return None

        family, size = parts

        # 현재 사이즈 인덱스
        try:
            current_idx = next(
                i for i, s in enumerate(size_order)
                if size.endswith(s) or size == s
            )
        except StopIteration:
            return None

        # 한 단계 작은 사이즈
        if current_idx > 0:
            return f"{family}.{size_order[current_idx - 1]}"

        return None

    def _estimate_savings(
        self,
        current_type: str,
        recommended_type: str
    ) -> float:
        """예상 절감액 계산"""
        # 실제로는 Pricing API 사용
        # 여기서는 간단한 추정
        size_factor = {
            'nano': 0.25, 'micro': 0.5, 'small': 1,
            'medium': 2, 'large': 4, 'xlarge': 8
        }

        current_factor = 1
        recommended_factor = 1

        for size, factor in size_factor.items():
            if size in current_type:
                current_factor = factor
            if size in recommended_type:
                recommended_factor = factor

        # 월간 기준 (시간당 $0.10 가정)
        hourly_rate = 0.10
        monthly_hours = 730

        current_cost = hourly_rate * current_factor * monthly_hours
        recommended_cost = hourly_rate * recommended_factor * monthly_hours

        return current_cost - recommended_cost

    def find_idle_resources(self) -> List[Dict]:
        """유휴 리소스 탐지"""
        idle_resources = []

        # EC2 인스턴스
        instances = self.ec2_client.describe_instances(
            Filters=[
                {'Name': 'tag:Project', 'Values': ['SludgeAI']},
                {'Name': 'instance-state-name', 'Values': ['running']}
            ]
        )

        for reservation in instances['Reservations']:
            for instance in reservation['Instances']:
                instance_id = instance['InstanceId']
                utilization = self.analyze_instance_utilization(
                    instance_id,
                    days=self.config.idle_duration_hours // 24
                )

                if utilization.get('CPUUtilization', {}).get('average', 100) < self.config.idle_threshold_percent:
                    idle_resources.append({
                        'resource_type': 'EC2',
                        'resource_id': instance_id,
                        'instance_type': instance['InstanceType'],
                        'cpu_utilization': utilization['CPUUtilization']['average'],
                        'recommendation': 'terminate_or_stop'
                    })

        return idle_resources


# =============================================================================
# Budget Manager
# =============================================================================

class BudgetManager:
    """예산 관리자"""

    def __init__(self, config: FinOpsConfig = None):
        self.config = config or FinOpsConfig()
        self.logger = logging.getLogger(__name__)

        self.budgets_client = boto3.client('budgets', region_name='us-east-1')
        self.sns_client = boto3.client('sns', region_name=self.config.aws_region)

    def create_budget(
        self,
        budget_name: str,
        monthly_limit: float,
        alert_thresholds: List[int] = None
    ):
        """예산 생성"""
        alert_thresholds = alert_thresholds or [50, 80, 100]

        try:
            # 예산 생성
            self.budgets_client.create_budget(
                AccountId=self._get_account_id(),
                Budget={
                    'BudgetName': budget_name,
                    'BudgetLimit': {
                        'Amount': str(monthly_limit),
                        'Unit': 'USD'
                    },
                    'CostFilters': {
                        'TagKeyValue': ['Project$SludgeAI']
                    },
                    'TimeUnit': 'MONTHLY',
                    'BudgetType': 'COST'
                },
                NotificationsWithSubscribers=[
                    {
                        'Notification': {
                            'NotificationType': 'ACTUAL',
                            'ComparisonOperator': 'GREATER_THAN',
                            'Threshold': threshold,
                            'ThresholdType': 'PERCENTAGE'
                        },
                        'Subscribers': [{
                            'SubscriptionType': 'SNS',
                            'Address': f'arn:aws:sns:{self.config.aws_region}:ACCOUNT:sludgeai-budget-alerts'
                        }]
                    }
                    for threshold in alert_thresholds
                ]
            )

            self.logger.info(f"Created budget: {budget_name}")

        except ClientError as e:
            self.logger.error(f"Failed to create budget: {e}")

    def _get_account_id(self) -> str:
        """AWS 계정 ID"""
        sts = boto3.client('sts')
        return sts.get_caller_identity()['Account']

    def check_budget_status(self, budget_name: str) -> Dict:
        """예산 상태 확인"""
        try:
            response = self.budgets_client.describe_budget(
                AccountId=self._get_account_id(),
                BudgetName=budget_name
            )

            budget = response['Budget']
            limit = float(budget['BudgetLimit']['Amount'])
            actual = float(budget.get('CalculatedSpend', {}).get('ActualSpend', {}).get('Amount', 0))
            forecast = float(budget.get('CalculatedSpend', {}).get('ForecastedSpend', {}).get('Amount', 0))

            return {
                'budget_name': budget_name,
                'limit': limit,
                'actual_spend': actual,
                'forecasted_spend': forecast,
                'utilization_percent': (actual / limit * 100) if limit > 0 else 0,
                'forecast_utilization_percent': (forecast / limit * 100) if limit > 0 else 0
            }

        except ClientError as e:
            self.logger.error(f"Failed to check budget: {e}")
            return {}


# =============================================================================
# FinOps Dashboard
# =============================================================================

class FinOpsDashboard:
    """FinOps 대시보드"""

    def __init__(self, config: FinOpsConfig = None):
        self.config = config or FinOpsConfig()
        self.cost_analyzer = CostAnalyzer(config)
        self.spot_manager = SpotInstanceManager(config)
        self.rightsizer = ResourceRightSizer(config)
        self.budget_manager = BudgetManager(config)
        self.logger = logging.getLogger(__name__)

    def generate_executive_summary(self) -> Dict:
        """경영진 요약 리포트"""
        # 비용 리포트
        cost_report = self.cost_analyzer.generate_cost_report(30)

        # 적정화 권장사항
        rightsizing_recs = self.rightsizer.get_rightsizing_recommendations()
        total_savings = sum(r['estimated_monthly_savings'] for r in rightsizing_recs)

        # 유휴 리소스
        idle_resources = self.rightsizer.find_idle_resources()

        # 스팟 절감
        spot_savings = self.spot_manager.get_spot_savings('m5.xlarge')

        return {
            'period': f"{cost_report.period_start.date()} ~ {cost_report.period_end.date()}",
            'total_cost': cost_report.total_cost,
            'forecast_month_end': cost_report.forecast_month_end,
            'top_services': dict(sorted(
                cost_report.by_service.items(),
                key=lambda x: x[1],
                reverse=True
            )[:5]),
            'optimization': {
                'rightsizing_opportunities': len(rightsizing_recs),
                'potential_monthly_savings': total_savings,
                'idle_resources': len(idle_resources),
                'spot_savings_percent': spot_savings.get('savings_percent', 0)
            },
            'recommendations': cost_report.savings_opportunities[:3],
            'generated_at': datetime.now().isoformat()
        }
