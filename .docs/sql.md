-- 1. user 表
CREATE TABLE "user" (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    device_id VARCHAR(100) NOT NULL UNIQUE,
    username VARCHAR(50) NOT NULL UNIQUE,
    password VARCHAR(255) NOT NULL,  -- 建议存储哈希后的密码
    island_type VARCHAR(20) NOT NULL,  -- 游戏阶段标识
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_user_device_id ON "user"(device_id);
CREATE INDEX idx_user_username ON "user"(username);
CREATE INDEX idx_user_island_type ON "user"(island_type);

-- 2. user_study_plan 表
CREATE TABLE user_study_plan (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID NOT NULL,
    dict_id BIGINT NOT NULL,
    is_activated BOOLEAN DEFAULT FALSE,
    learned_percentage DECIMAL(5,2) DEFAULT 0.00 CHECK (learned_percentage BETWEEN 0 AND 100),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES "user"(id) ON DELETE CASCADE
);

CREATE INDEX idx_user_study_plan_user_id ON user_study_plan(user_id);
CREATE INDEX idx_user_study_plan_dict_id ON user_study_plan(dict_id);
CREATE INDEX idx_user_study_plan_activated ON user_study_plan(is_activated);

-- 3. dictionaries 表
CREATE TABLE dictionaries (
    id BIGSERIAL PRIMARY KEY,
    dict_name VARCHAR(100) NOT NULL,
    dict_num INTEGER DEFAULT 0,
    cover_url VARCHAR(500),
    description TEXT,
    level VARCHAR(50),  -- CET4, CET6, TOEFL, IELTS 等
    updated_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dictionaries_level ON dictionaries(level);
CREATE INDEX idx_dictionaries_name ON dictionaries(dict_name);

-- 4. words 表
CREATE TABLE words (
    id BIGSERIAL PRIMARY KEY,
    words VARCHAR(100) NOT NULL UNIQUE,
    created_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_words_word ON words(words);

-- 5. words_meanings 表
CREATE TABLE words_meanings (
    id BIGSERIAL PRIMARY KEY,
    word_id BIGINT NOT NULL,
    part_of_speech VARCHAR(20) NOT NULL,  -- noun, verb, adjective, adverb 等
    inner_id SMALLINT NOT NULL,
    chinese_translation TEXT NOT NULL,
    created_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (word_id) REFERENCES words(id) ON DELETE CASCADE,
    UNIQUE (word_id, part_of_speech, inner_id)
);

CREATE INDEX idx_words_meanings_word_id ON words_meanings(word_id);

-- 6. dict_word_meanings 表
CREATE TABLE dict_word_meanings (
    id BIGSERIAL PRIMARY KEY,
    dict_id BIGINT NOT NULL,
    word_id BIGINT NOT NULL,
    meaning_id BIGINT NOT NULL,
    sort_order INTEGER DEFAULT 0,
    is_key_meaning BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (dict_id) REFERENCES dictionaries(id) ON DELETE CASCADE,
    FOREIGN KEY (word_id) REFERENCES words(id) ON DELETE CASCADE,
    FOREIGN KEY (meaning_id) REFERENCES words_meanings(id) ON DELETE CASCADE,
    UNIQUE (dict_id, word_id, meaning_id)
);

CREATE INDEX idx_dict_word_meanings_dict_id ON dict_word_meanings(dict_id);
CREATE INDEX idx_dict_word_meanings_word_id ON dict_word_meanings(word_id);
CREATE INDEX idx_dict_word_meanings_sort ON dict_word_meanings(dict_id, sort_order);

-- 7. user_ongoing_plan 表
CREATE TABLE user_ongoing_plan (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID NOT NULL,
    plan_id BIGINT NOT NULL,
    words VARCHAR(100) NOT NULL,
    part_of_speech VARCHAR(20) NOT NULL,
    chinese_translation TEXT NOT NULL,
    is_learned BOOLEAN DEFAULT FALSE,
    learned_time TIMESTAMP,
    is_reviewed BOOLEAN DEFAULT FALSE,
    reviewed_typed SMALLINT DEFAULT 0 CHECK (reviewed_typed BETWEEN 0 AND 2),
    reviewed_time TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES "user"(id) ON DELETE CASCADE,
    FOREIGN KEY (plan_id) REFERENCES user_study_plan(id) ON DELETE CASCADE
);

CREATE INDEX idx_user_ongoing_plan_user_id ON user_ongoing_plan(user_id);
CREATE INDEX idx_user_ongoing_plan_plan_id ON user_ongoing_plan(plan_id);
CREATE INDEX idx_user_ongoing_plan_is_learned ON user_ongoing_plan(is_learned);
CREATE INDEX idx_user_ongoing_plan_is_reviewed ON user_ongoing_plan(is_reviewed);
CREATE INDEX idx_user_ongoing_plan_words ON user_ongoing_plan(words);

-- 8. conversations 表
CREATE TABLE conversations (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID NOT NULL,
    device_id VARCHAR(100) NOT NULL,
    object_name VARCHAR(100) NOT NULL,
    object_identification VARCHAR(100),
    conversation_summary TEXT,
    island_type VARCHAR(20) NOT NULL,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES "user"(id) ON DELETE CASCADE
);

CREATE INDEX idx_conversations_user_id ON conversations(user_id);
CREATE INDEX idx_conversations_device_id ON conversations(device_id);
CREATE INDEX idx_conversations_object_name ON conversations(object_name);
CREATE INDEX idx_conversations_active ON conversations(is_active);
CREATE INDEX idx_conversations_island_type ON conversations(island_type);

-- 9. long_term_memory 表
CREATE TABLE long_term_memory (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID NOT NULL,
    device_id VARCHAR(100) NOT NULL,
    object_name VARCHAR(100) NOT NULL,
    object_identification VARCHAR(100),
    island_type VARCHAR(20) NOT NULL,
    conversation_num INTEGER DEFAULT 1,
    last_conversation_summary TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES "user"(id) ON DELETE CASCADE,
    UNIQUE (user_id, device_id, island_type, object_name)
);

CREATE INDEX idx_long_term_memory_user_id ON long_term_memory(user_id);
CREATE INDEX idx_long_term_memory_device_id ON long_term_memory(device_id);
CREATE INDEX idx_long_term_memory_composite ON long_term_memory(user_id, device_id, island_type, object_name);

-- 10. messages 表
CREATE TABLE messages (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID NOT NULL,
    device_id VARCHAR(100) NOT NULL,
    conversation_id BIGINT NOT NULL,
    sender VARCHAR(10) NOT NULL CHECK (sender IN ('ai', 'human')),
    message TEXT NOT NULL,
    words_used TEXT[],  -- PostgreSQL 数组类型,存储使用的单词
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES "user"(id) ON DELETE CASCADE,
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);

CREATE INDEX idx_messages_conversation_id ON messages(conversation_id);
CREATE INDEX idx_messages_user_id ON messages(user_id);
CREATE INDEX idx_messages_sender ON messages(sender);
CREATE INDEX idx_messages_created_at ON messages(created_at);

-- 11. preset_object_identification 表
CREATE TABLE preset_object_identification (
    id BIGSERIAL PRIMARY KEY,
    island_type VARCHAR(20) NOT NULL,
    object_name VARCHAR(100) NOT NULL,
    object_identification VARCHAR(100) NOT NULL,
    description TEXT,
    UNIQUE (island_type, object_name)
);

CREATE INDEX idx_preset_object_island_type ON preset_object_identification(island_type);
CREATE INDEX idx_preset_object_name ON preset_object_identification(object_name);

-- 12. agent_system_prompt 表
CREATE TABLE agent_system_prompt (
    id BIGSERIAL PRIMARY KEY,
    island_type VARCHAR(20) NOT NULL UNIQUE,
    system_prompt_1 TEXT,
    system_prompt_2 TEXT,
    system_prompt_3 TEXT,
    system_prompt_4 TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 添加触发器：自动更新 updated_at 字段
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

CREATE TRIGGER update_user_study_plan_updated_at BEFORE UPDATE ON user_study_plan 
FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_user_ongoing_plan_updated_at BEFORE UPDATE ON user_ongoing_plan 
FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_agent_system_prompt_updated_at BEFORE UPDATE ON agent_system_prompt 
FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();