"""
user_system 应用的工具函数
"""
from decimal import Decimal
from .models import UserStudyPlan, UserOngoingPlan, DictChapter
import logging

logger = logging.getLogger(__name__)

# 解锁下一个章节的阈值（百分比）
UNLOCK_THRESHOLD = Decimal('80.00')


def update_learned_percentage(plan_id=None, user_id=None):
    """
    更新学习计划的 learned_percentage 字段（按章节计算），并检查是否需要解锁下一个章节

    计算公式（加权计分制）:
        每个单词根据 learned_type 分配权重：
          not_started → 0 分
          learning    → 1 分
          review_due  → 2 分
          mastered    → 3 分
        learned_percentage = (总分 / 60) × 100

        示例：20 个单词全部为 review_due → 20×2 = 40 → 40/60×100 = 66.67%

    解锁逻辑: 当某个章节的 learned_percentage >= 80% 时，解锁下一个章节

    Args:
        plan_id: 学习计划ID，如果提供则只更新该计划
        user_id: 用户ID，如果提供则更新该用户的所有计划（plan_id优先）

    Returns:
        int: 更新的计划数量
    """
    # learned_type 权重映射
    WEIGHT_MAP = {
        'not_started': 0,
        'learning': 1,
        'review_due': 2,
        'mastered': 3,
    }
    MAX_SCORE = Decimal('60')  # 满分分母

    updated_count = 0

    try:
        # 确定要更新的计划范围
        if plan_id:
            plans = UserStudyPlan.objects.filter(id=plan_id).select_related('dictionary')
        elif user_id:
            plans = UserStudyPlan.objects.filter(user_id=user_id).select_related('dictionary')
        else:
            plans = UserStudyPlan.objects.all().select_related('dictionary')

        # 用于记录需要检查解锁的 (user_id, dictionary_id) 组合
        unlock_check_set = set()

        for plan in plans:
            try:
                # 获取该计划下所有单词的 learned_type
                ongoing_words = UserOngoingPlan.objects.filter(
                    plan_id=plan.id
                ).values_list('learned_type', flat=True)

                word_list = list(ongoing_words)
                if not word_list:
                    logger.warning(
                        f"计划 {plan.id} (字典 {plan.dictionary_id}, 章节 {plan.chapter_inner_id}) "
                        f"在 user_ongoing_plan 中没有记录，跳过更新"
                    )
                    continue

                # 计算加权总分
                total_score = sum(WEIGHT_MAP.get(lt, 0) for lt in word_list)

                # 计算百分比: total_score / 60 * 100
                percentage = Decimal(total_score) / MAX_SCORE * Decimal('100')
                # 上限 100.00
                percentage = min(percentage, Decimal('100.00'))
                percentage = percentage.quantize(Decimal('0.01'))

                plan.learned_percentage = percentage
                plan.save(update_fields=['learned_percentage'])

                updated_count += 1
                logger.debug(
                    f"更新计划 {plan.id} (章节 {plan.chapter_inner_id}) 的 learned_percentage: "
                    f"total_score={total_score}, word_count={len(word_list)}, "
                    f"percentage={percentage}"
                )

                unlock_check_set.add((plan.user_id, plan.dictionary_id))

            except Exception as e:
                logger.error(f"更新计划 {plan.id} 的 learned_percentage 时出错: {e}", exc_info=True)
                continue

        # 检查并解锁下一个章节
        for user_id_check, dict_id in unlock_check_set:
            try:
                check_and_unlock_next_chapter(user_id_check, dict_id)
            except Exception as e:
                logger.error(f"检查解锁章节时出错 (user={user_id_check}, dict={dict_id}): {e}", exc_info=True)

        logger.info(f"learned_percentage 更新完成，共更新 {updated_count} 个计划")
        return updated_count

    except Exception as e:
        logger.error(f"更新 learned_percentage 时出错: {e}", exc_info=True)
        return updated_count


def check_and_unlock_next_chapter(user_id, dictionary_id):
    """
    检查并解锁下一个章节

    逻辑: 遍历该用户该字典的所有章节计划（按 chapter_inner_id 排序），
    如果某个已解锁的章节 learned_percentage >= 80%，则解锁下一个章节

    Args:
        user_id: 用户ID
        dictionary_id: 字典ID

    Returns:
        int: 解锁的章节数量
    """
    unlocked_count = 0

    try:
        plans = list(UserStudyPlan.objects.filter(
            user_id=user_id,
            dictionary_id=dictionary_id
        ).order_by('chapter_inner_id'))

        if not plans:
            return 0

        for i, plan in enumerate(plans):
            if not plan.is_locked and plan.learned_percentage >= UNLOCK_THRESHOLD:
                if i + 1 < len(plans):
                    next_plan = plans[i + 1]
                    if next_plan.is_locked:
                        next_plan.is_locked = False
                        next_plan.save(update_fields=['is_locked'])
                        unlocked_count += 1
                        logger.info(
                            f"已解锁章节: user={user_id}, dict={dictionary_id}, "
                            f"chapter={next_plan.chapter_inner_id} "
                            f"(前一章节进度: {plan.learned_percentage}%)"
                        )

        return unlocked_count

    except Exception as e:
        logger.error(f"检查解锁章节时出错: {e}", exc_info=True)
        return unlocked_count
