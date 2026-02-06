agent_system_prompt表：
 - 把"islang_type"字段更名为"chapter_name"

 dictionaries表：
 - 把"island_num"字段更名为"chapter_num"

long_term_memory表:
 - 直接删除

messages表:
 - 把"words_used"字段更名为"words_used_id"
 - 新增"meet_count"字段，int8

preset_object_identification表:
 - 新增"object_name_english"字段，varchar(100)
 - 新增"description_english"字段，text

conversations表:
 - 删除"conversation_summary"字段
 - 新增"meet_count"字段，int8
 - 新增"updated_at"字段，时间戳

dict_island表:
 - 表名更名为"dict_chapter"，请注意如果有其他表外键指向它，修改下

user_ongoing_plan表:
 - 删除"is_learned"字段
 - 删除"learned_time"字段
 - 删除"is_reviewed"字段
 - 删除"reviewed_typed"字段
 - 删除"reviewed_time"字段
 - 把"dict_island_id"字段更名为"dict_chapter_id"
 - 新增"learned_type"字段,可以varchar（未来只会放：not_started/learning/review_due/mastered这四个）
 - 新增"is_frozen"字段，boolean

新增"longterm_memories"表
 - id
 - conversation_id 外键指向conversations表
 - personality_traits  jsonb  （例如 ["好奇","外向","愿意尝试"]）
 - interest_topics jsonb
 - motivation_triggers jsonb
 - updated_time
 - english_level VARCHAR(1) + CHECK (english_level IN ('A','B','C','D'))

新增"words_mastery"表
 - id
 - conversation_id 外键指向conversations表
 - cognition float（使用时取在0-1之间）
 - usage float（使用时取在0-1之间）
 - fluency float（使用时取在0-1之间）
 - mastery float （使用时取在0-1之间）
 - confidence float（使用时取在0-1之间）
 - is_passed boolean
 - created_time
 - meet_count int8