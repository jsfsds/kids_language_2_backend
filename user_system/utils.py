"""
user_system 应用的工具函数
"""
from decimal import Decimal
from .models import UserStudyPlan, UserOngoingPlan, DictIsland
import logging

logger = logging.getLogger(__name__)

# 解锁下一个岛屿的阈值（百分比）
UNLOCK_THRESHOLD = Decimal('80.00')


def update_learned_percentage(plan_id=None, user_id=None):
    """
    更新学习计划的 learned_percentage 字段（按岛屿计算），并检查是否需要解锁下一个岛屿
    
    计算公式: (is_learned=true的数量 + is_reviewed=true的数量) / (该岛屿在dict_island中的记录数 * 2) * 100
    
    解锁逻辑: 当某个岛屿的 learned_percentage >= 80% 时，解锁下一个岛屿
    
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
            plans = UserStudyPlan.objects.filter(id=plan_id).select_related('dictionary')
        elif user_id:
            plans = UserStudyPlan.objects.filter(user_id=user_id).select_related('dictionary')
        else:
            # 如果都不提供，更新所有计划
            plans = UserStudyPlan.objects.all().select_related('dictionary')
        
        # 用于记录需要检查解锁的 (user_id, dictionary_id) 组合
        unlock_check_set = set()
        
        for plan in plans:
            try:
                # 获取该岛屿在 dict_island 中的记录数（即该岛屿包含的单词数）
                island_word_count = DictIsland.objects.filter(
                    dictionary_id=plan.dictionary_id,
                    island_inner_id=plan.island_inner_id
                ).count()
                
                # 如果岛屿没有单词，跳过计算
                if island_word_count == 0:
                    logger.warning(
                        f"计划 {plan.id} (字典 {plan.dictionary_id}, 岛屿 {plan.island_inner_id}) "
                        f"在 dict_island 中没有记录，跳过更新"
                    )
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
                
                # 计算百分比: (learned_count + reviewed_count) / (island_word_count * 2) * 100
                total_count = learned_count + reviewed_count
                denominator = island_word_count * 2
                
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
                    f"更新计划 {plan.id} (岛屿 {plan.island_inner_id}) 的 learned_percentage: "
                    f"learned={learned_count}, reviewed={reviewed_count}, "
                    f"total={total_count}, island_word_count={island_word_count}, percentage={percentage}"
                )
                
                # 记录需要检查解锁的组合
                unlock_check_set.add((plan.user_id, plan.dictionary_id))
                
            except Exception as e:
                logger.error(f"更新计划 {plan.id} 的 learned_percentage 时出错: {e}", exc_info=True)
                continue
        
        # 检查并解锁下一个岛屿
        for user_id_check, dict_id in unlock_check_set:
            try:
                check_and_unlock_next_island(user_id_check, dict_id)
            except Exception as e:
                logger.error(f"检查解锁岛屿时出错 (user={user_id_check}, dict={dict_id}): {e}", exc_info=True)
        
        logger.info(f"learned_percentage 更新完成，共更新 {updated_count} 个计划")
        return updated_count
        
    except Exception as e:
        logger.error(f"更新 learned_percentage 时出错: {e}", exc_info=True)
        return updated_count


def check_and_unlock_next_island(user_id, dictionary_id):
    """
    检查并解锁下一个岛屿
    
    逻辑: 遍历该用户该字典的所有岛屿计划（按 island_inner_id 排序），
    如果某个已解锁的岛屿 learned_percentage >= 80%，则解锁下一个岛屿
    
    Args:
        user_id: 用户ID
        dictionary_id: 字典ID
    
    Returns:
        int: 解锁的岛屿数量
    """
    unlocked_count = 0
    
    try:
        # 获取该用户该字典的所有岛屿计划，按 island_inner_id 排序
        plans = list(UserStudyPlan.objects.filter(
            user_id=user_id,
            dictionary_id=dictionary_id
        ).order_by('island_inner_id'))
        
        if not plans:
            return 0
        
        # 遍历计划，检查解锁条件
        for i, plan in enumerate(plans):
            # 如果当前岛屿已解锁且进度 >= 80%
            if not plan.is_locked and plan.learned_percentage >= UNLOCK_THRESHOLD:
                # 检查下一个岛屿是否存在且锁定
                if i + 1 < len(plans):
                    next_plan = plans[i + 1]
                    if next_plan.is_locked:
                        # 解锁下一个岛屿
                        next_plan.is_locked = False
                        next_plan.save(update_fields=['is_locked'])
                        unlocked_count += 1
                        logger.info(
                            f"已解锁岛屿: user={user_id}, dict={dictionary_id}, "
                            f"island={next_plan.island_inner_id} (前一岛屿进度: {plan.learned_percentage}%)"
                        )
        
        return unlocked_count
        
    except Exception as e:
        logger.error(f"检查解锁岛屿时出错: {e}", exc_info=True)
        return unlocked_count

