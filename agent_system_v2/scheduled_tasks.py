"""
agent_system_v2 定时任务模块
处理：
1. 冻结单词的解冻（is_frozen thawing）
2. 定期更新所有学习计划的 learned_percentage
"""
import logging
import threading
import time
from datetime import timedelta
from django.utils import timezone
from django.db import connection

logger = logging.getLogger(__name__)

# 解冻时间配置
THAW_DURATION = {
    "learning": timedelta(hours=24),      # not_started → learning: 24小时后解冻
    "review_due": timedelta(days=3),      # learning → review_due: 3天后解冻
    # mastered: 永不解冻
}

# 执行间隔（秒）
TASK_INTERVAL_SECONDS = 1800  # 30 分钟


def thaw_frozen_words():
    """
    检查并解冻已到期的冻结单词

    规则：
    - learned_type='learning' 且 is_frozen=True 且 updated_at > 24小时前 → 解冻
    - learned_type='review_due' 且 is_frozen=True 且 updated_at > 3天前 → 解冻
    - learned_type='mastered' 且 is_frozen=True → 保持冻结（不处理）
    """
    try:
        connection.ensure_connection()

        from user_system.models import UserOngoingPlan

        logger.info("开始执行定时任务：解冻冻结单词")

        now = timezone.now()
        total_thawed = 0

        for learned_type, duration in THAW_DURATION.items():
            threshold_time = now - duration

            # 查找需要解冻的记录
            frozen_words = UserOngoingPlan.objects.filter(
                is_frozen=True,
                learned_type=learned_type,
                updated_at__lt=threshold_time,
            )

            count = frozen_words.count()
            if count > 0:
                frozen_words.update(is_frozen=False)
                total_thawed += count
                logger.info(
                    f"已解冻 {count} 个 learned_type={learned_type} 的单词"
                    f"（阈值: {duration}）"
                )

        logger.info(f"定时任务完成：解冻冻结单词，共解冻 {total_thawed} 个")

    except Exception as e:
        logger.error(f"解冻冻结单词定时任务出错: {e}", exc_info=True)


def update_all_plans_learned_percentage():
    """
    更新所有学习计划的 learned_percentage
    """
    try:
        connection.ensure_connection()

        from user_system.utils import update_learned_percentage

        logger.info("开始执行定时任务：更新所有学习计划的 learned_percentage")

        updated_count = update_learned_percentage()

        logger.info(
            f"定时任务完成：更新 learned_percentage，共更新 {updated_count} 个计划"
        )

    except Exception as e:
        logger.error(f"更新 learned_percentage 定时任务出错: {e}", exc_info=True)


def start_scheduled_tasks():
    """
    启动定时任务后台线程
    每 30 分钟执行一次解冻检查和 learned_percentage 更新
    """
    def run_periodically():
        """定期执行任务"""
        # 首次启动等待 60 秒（让 Django 完全初始化）
        time.sleep(60)

        # 首次执行
        try:
            thaw_frozen_words()
            update_all_plans_learned_percentage()
        except Exception as e:
            logger.error(f"定时任务首次执行出错: {e}", exc_info=True)

        # 循环执行
        while True:
            try:
                time.sleep(TASK_INTERVAL_SECONDS)
                thaw_frozen_words()
                update_all_plans_learned_percentage()
            except Exception as e:
                logger.error(f"定时任务执行出错: {e}", exc_info=True)

    task_thread = threading.Thread(target=run_periodically, daemon=True)
    task_thread.start()
    logger.info(
        f"agent_system_v2 定时任务线程已启动，"
        f"每 {TASK_INTERVAL_SECONDS // 60} 分钟执行一次"
        f"（解冻冻结单词 + 更新 learned_percentage）"
    )
