"""
user_system 应用的工具函数
"""
from decimal import Decimal
from .models import UserStudyPlan, UserOngoingPlan
import logging

logger = logging.getLogger(__name__)


def update_learned_percentage(plan_id=None, user_id=None):
    """
    更新学习计划的 learned_percentage 字段
    
    计算公式: (is_learned=true的数量 + is_reviewed=true的数量) / (对应dictionaries的dict_num * 2)
    
    Args:
        plan_id: 学习计划ID，如果提供则只更新该计划
        user_id: 用户ID，如果提供则更新该用户的所有计划（plan_id优先）
    
    Returns:
        int: 更新的计划数量
    """
    updated_count = 0
    
    try:
        # 确定要更新的计划范围
        if plan_id:
            plans = UserStudyPlan.objects.filter(id=plan_id)
        elif user_id:
            plans = UserStudyPlan.objects.filter(user_id=user_id)
        else:
            # 如果都不提供，更新所有计划
            plans = UserStudyPlan.objects.all()
        
        for plan in plans:
            try:
                # 获取对应的字典
                dictionary = plan.dictionary
                dict_num = dictionary.dict_num
                
                # 如果 dict_num 为 0，跳过计算（避免除零错误）
                if dict_num == 0:
                    logger.warning(f"计划 {plan.id} 对应的字典 {dictionary.id} 的 dict_num 为 0，跳过更新")
                    continue
                
                # 统计 is_learned=true 的数量
                learned_count = UserOngoingPlan.objects.filter(
                    plan_id=plan.id,
                    is_learned=True
                ).count()
                
                # 统计 is_reviewed=true 的数量
                reviewed_count = UserOngoingPlan.objects.filter(
                    plan_id=plan.id,
                    is_reviewed=True
                ).count()
                
                # 计算百分比: (learned_count + reviewed_count) / (dict_num * 2) * 100
                total_count = learned_count + reviewed_count
                denominator = dict_num * 2
                
                if denominator > 0:
                    percentage = Decimal(total_count) / Decimal(denominator) * Decimal('100')
                    # 保留两位小数
                    percentage = percentage.quantize(Decimal('0.01'))
                else:
                    percentage = Decimal('0.00')
                
                # 更新计划的 learned_percentage
                plan.learned_percentage = percentage
                plan.save(update_fields=['learned_percentage'])
                
                updated_count += 1
                logger.debug(
                    f"更新计划 {plan.id} 的 learned_percentage: "
                    f"learned={learned_count}, reviewed={reviewed_count}, "
                    f"total={total_count}, dict_num={dict_num}, percentage={percentage}"
                )
                
            except Exception as e:
                logger.error(f"更新计划 {plan.id} 的 learned_percentage 时出错: {e}", exc_info=True)
                continue
        
        logger.info(f"learned_percentage 更新完成，共更新 {updated_count} 个计划")
        return updated_count
        
    except Exception as e:
        logger.error(f"更新 learned_percentage 时出错: {e}", exc_info=True)
        return updated_count

