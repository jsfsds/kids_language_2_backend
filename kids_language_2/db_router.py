"""
数据库路由器
- default (kid_language_4): user_system, agent_system_v2, 以及 Django 内置应用
- legacy  (kid_language_3): agent_system（旧版，保持不动）
"""

# 使用旧数据库的应用
LEGACY_APPS = {"agent_system"}

# 使用新数据库的应用（显式列出，其余走 default）
DEFAULT_APPS = {"user_system", "agent_system_v2"}


class DatabaseRouter:
    """根据 app_label 选择数据库"""

    def db_for_read(self, model, **hints):
        if model._meta.app_label in LEGACY_APPS:
            return "legacy"
        return "default"

    def db_for_write(self, model, **hints):
        if model._meta.app_label in LEGACY_APPS:
            return "legacy"
        return "default"

    def allow_relation(self, obj1, obj2, **hints):
        """
        同一数据库内的模型允许关联；
        跨库（legacy ↔ default）不允许。
        """
        db1 = "legacy" if obj1._meta.app_label in LEGACY_APPS else "default"
        db2 = "legacy" if obj2._meta.app_label in LEGACY_APPS else "default"
        return db1 == db2

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        """
        控制 migrate 命令的目标数据库：
        - agent_system 只迁移到 legacy
        - 其他所有应用只迁移到 default
        """
        if app_label in LEGACY_APPS:
            return db == "legacy"
        # user_system, agent_system_v2, auth, admin, sessions 等 → default
        return db == "default"
