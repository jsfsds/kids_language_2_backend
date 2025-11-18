"""
定时任务模块
处理定期执行的背景任务
"""
import logging
import threading
import time
from datetime import timedelta
from django.utils import timezone
from django.db import connection

logger = logging.getLogger(__name__)


def check_and_update_review_status():
    """
    检查并更新复习状态
    每30分钟执行一次
    
    检查所有已绑定设备的用户，对于他们激活的学习计划中：
    - is_learned=True 且 reviewed_typed=0 的单词
    - 如果 learned_time 距离现在超过60分钟，将 reviewed_typed 设置为1
    """
    try:
        # 确保数据库连接是活跃的
        connection.ensure_connection()
        
        # 延迟导入，确保Django应用已完全初始化
        from user_system.models import User, UserStudyPlan, UserOngoingPlan
        
        logger.info("开始执行定时任务：检查并更新复习状态")
        
        # 查询所有已绑定设备的用户
        users_with_devices = User.objects.filter(device_id__isnull=False).exclude(device_id='')
        
        updated_count = 0
        
        for user in users_with_devices:
            try:
                # 查询用户激活的学习计划
                activated_plans = UserStudyPlan.objects.filter(
                    user=user,
                    is_activated=True
                )
                
                for plan in activated_plans:
                    # 查询 is_learned=True 且 reviewed_typed=0 的单词
                    words_to_check = UserOngoingPlan.objects.filter(
                        plan=plan,
                        is_learned=True,
                        reviewed_typed=0
                    )
                    
                    # 计算60分钟前的时间
                    sixty_minutes_ago = timezone.now() - timedelta(minutes=60)
                    
                    # 检查每个单词的 learned_time
                    for word_record in words_to_check:
                        if word_record.learned_time and word_record.learned_time < sixty_minutes_ago:
                            # 更新 reviewed_typed 为 1
                            word_record.reviewed_typed = 1
                            word_record.save()
                            updated_count += 1
                            logger.debug(
                                f"用户 {user.username} 的单词 {word_record.words} "
                                f"({word_record.part_of_speech}) 已学习超过60分钟，设置 reviewed_typed=1"
                            )
            
            except Exception as e:
                logger.error(f"处理用户 {user.username} 的复习状态时出错: {e}", exc_info=True)
                continue
        
        logger.info(f"定时任务完成：检查并更新复习状态，共更新 {updated_count} 条记录")
        
    except Exception as e:
        logger.error(f"执行定时任务时出错: {e}", exc_info=True)


def update_all_plans_learned_percentage():
    """
    更新所有学习计划的 learned_percentage
    每30分钟执行一次
    """
    try:
        # 确保数据库连接是活跃的
        connection.ensure_connection()
        
        # 延迟导入，确保Django应用已完全初始化
        from user_system.utils import update_learned_percentage
        
        logger.info("开始执行定时任务：更新所有学习计划的 learned_percentage")
        
        # 更新所有计划
        updated_count = update_learned_percentage()
        
        logger.info(f"定时任务完成：更新所有学习计划的 learned_percentage，共更新 {updated_count} 个计划")
        
    except Exception as e:
        logger.error(f"执行定时任务时出错: {e}", exc_info=True)


def start_scheduled_tasks():
    """
    启动定时任务
    每30分钟执行一次 check_and_update_review_status 和 update_all_plans_learned_percentage
    """
    def run_periodically():
        """定期执行任务的函数"""
        # 首次启动时立即执行一次
        try:
            check_and_update_review_status()
            update_all_plans_learned_percentage()
        except Exception as e:
            logger.error(f"定时任务首次执行出错: {e}", exc_info=True)
        
        # 然后每30分钟执行一次
        while True:
            try:
                # 等待30分钟（1800秒）
                time.sleep(1800)
                # 执行任务
                check_and_update_review_status()
                update_all_plans_learned_percentage()
            except Exception as e:
                logger.error(f"定时任务执行出错: {e}", exc_info=True)
    
    # 创建后台线程运行定时任务
    task_thread = threading.Thread(target=run_periodically, daemon=True)
    task_thread.start()
    logger.info("定时任务线程已启动，每30分钟检查一次复习状态并更新所有学习计划的 learned_percentage")

