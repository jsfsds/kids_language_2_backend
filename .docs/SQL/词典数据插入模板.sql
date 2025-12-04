-- ============================================================
-- 词典数据插入 SQL 模板
-- 使用说明：根据 xlsx 数据修改下方变量和 VALUES，在 Navicat/PgAdmin 中执行
-- ============================================================

-- ============================================================
-- 情况1：插入新词典
-- ============================================================

-- 步骤1：检查并插入缺失的单词到 words 表
-- 先在 xlsx 中整理出所有单词，替换下方 VALUES
INSERT INTO words (words, created_time)
SELECT word, NOW()
FROM (VALUES 
    ('apple'),
    ('book'),
    ('cat')
    -- ... 添加更多单词
) AS new_words(word)
WHERE NOT EXISTS ( 
    SELECT 1 FROM words w WHERE w.words = new_words.word
);


-- 步骤2：检查并插入缺失的单词释义到 words_meanings 表
-- 需要先查询 words 表获取 word_id，然后插入
-- inner_id 用于区分同一单词同一词性的不同释义（通常从1开始）
INSERT INTO words_meanings (word_id, part_of_speech, inner_id, chinese_translation, created_time)
SELECT w.id, nm.part_of_speech, nm.inner_id, nm.chinese_translation, NOW()
FROM (VALUES 
    ('apple', 'n.', 1, '苹果'),
    ('apple', 'n.', 2, '苹果树'),
    ('book', 'n.', 1, '书'),
    ('book', 'v.', 1, '预订'),
    ('cat', 'n.', 1, '猫')
    -- ... 添加更多释义 (word, part_of_speech, inner_id, chinese_translation)
) AS nm(word, part_of_speech, inner_id, chinese_translation)
JOIN words w ON w.words = nm.word
WHERE NOT EXISTS (
    SELECT 1 FROM words_meanings wm 
    WHERE wm.word_id = w.id 
    AND wm.part_of_speech = nm.part_of_speech 
    AND wm.inner_id = nm.inner_id
);


-- 步骤3：插入新词典到 dictionaries 表
-- 修改下方变量值
INSERT INTO dictionaries (dict_name, dict_num, cover_url, description, island_num, updated_time, created_time)
VALUES (
    '基础英语词汇',      -- dict_name: 词典名称
    0,                   -- dict_num: 单词数量（稍后更新）
    NULL,                -- cover_url: 封面URL
    '适合初学者的基础词汇', -- description: 描述
    0,                   -- island_num: 关卡数量（稍后更新）
    NOW(),
    NOW()
);

-- 获取刚插入的词典ID（用于后续步骤）
-- SELECT id FROM dictionaries WHERE dict_name = '基础英语词汇';


-- 步骤4：插入词典-单词-释义映射到 dict_word_meanings 表
-- 需要手动设置 dictionary_id（上一步获取的ID）
-- sort_order 从1开始递增
DO $$
DECLARE
    v_dict_id BIGINT := 1;  -- ★★★ 修改为实际的 dictionary_id ★★★
    v_sort_order INT := 0;
BEGIN
    -- 插入映射关系
    INSERT INTO dict_word_meanings (dictionary_id, word_id, meaning_id, sort_order, created_at)
    SELECT 
        v_dict_id,
        w.id,
        wm.id,
        ROW_NUMBER() OVER (ORDER BY nm.order_num),
        NOW()
    FROM (VALUES 
        (1, 'apple', 'n.', 1),      -- (排序号, word, part_of_speech, inner_id)
        (2, 'apple', 'n.', 2),
        (3, 'book', 'n.', 1),
        (4, 'book', 'v.', 1),
        (5, 'cat', 'n.', 1)
        -- ... 添加更多映射
    ) AS nm(order_num, word, part_of_speech, inner_id)
    JOIN words w ON w.words = nm.word
    JOIN words_meanings wm ON wm.word_id = w.id 
        AND wm.part_of_speech = nm.part_of_speech 
        AND wm.inner_id = nm.inner_id;
    
    -- 更新词典的 dict_num
    UPDATE dictionaries 
    SET dict_num = (SELECT COUNT(*) FROM dict_word_meanings WHERE dictionary_id = v_dict_id)
    WHERE id = v_dict_id;
END $$;


-- ============================================================
-- 情况2：插入词典关卡数据
-- ============================================================

-- 步骤1：更新词典的岛屿数量
UPDATE dictionaries 
SET island_num = 5  -- ★★★ 修改为实际的岛屿数量 ★★★
WHERE id = 1;       -- ★★★ 修改为实际的 dictionary_id ★★★


-- 步骤2：插入关卡数据到 dict_island 表
-- 每个关卡包含的单词通过 dict_word_meaning_id 关联
DO $$
DECLARE
    v_dict_id BIGINT := 1;  -- ★★★ 修改为实际的 dictionary_id ★★★
BEGIN
    -- 岛屿1的单词
    INSERT INTO dict_island (dictionary_id, dict_word_meaning_id, island_inner_id, created_time)
    SELECT 
        v_dict_id,
        dwm.id,
        1,  -- island_inner_id = 1 (第1个岛屿)
        NOW()
    FROM dict_word_meanings dwm
    JOIN words w ON w.id = dwm.word_id
    JOIN words_meanings wm ON wm.id = dwm.meaning_id
    WHERE dwm.dictionary_id = v_dict_id
    AND (w.words, wm.part_of_speech, wm.inner_id) IN (
        ('apple', 'n.', 1),
        ('book', 'n.', 1)
        -- ... 添加更多岛屿1的单词
    );
    
    -- 岛屿2的单词
    INSERT INTO dict_island (dictionary_id, dict_word_meaning_id, island_inner_id, created_time)
    SELECT 
        v_dict_id,
        dwm.id,
        2,  -- island_inner_id = 2 (第2个岛屿)
        NOW()
    FROM dict_word_meanings dwm
    JOIN words w ON w.id = dwm.word_id
    JOIN words_meanings wm ON wm.id = dwm.meaning_id
    WHERE dwm.dictionary_id = v_dict_id
    AND (w.words, wm.part_of_speech, wm.inner_id) IN (
        ('cat', 'n.', 1),
        ('book', 'v.', 1)
        -- ... 添加更多岛屿2的单词
    );
    
    -- 继续添加更多岛屿...
END $$;


-- ============================================================
-- 辅助查询：验证数据
-- ============================================================

-- 查看词典列表
SELECT id, dict_name, dict_num, island_num FROM dictionaries;

-- 查看某词典的所有单词映射
SELECT 
    dwm.id as dwm_id,
    dwm.sort_order,
    w.words,
    wm.part_of_speech,
    wm.chinese_translation
FROM dict_word_meanings dwm
JOIN words w ON w.id = dwm.word_id
JOIN words_meanings wm ON wm.id = dwm.meaning_id
WHERE dwm.dictionary_id = 1  -- ★★★ 修改为实际的 dictionary_id ★★★
ORDER BY dwm.sort_order;

-- 查看某词典各岛屿的单词数量
SELECT 
    di.island_inner_id,
    COUNT(*) as word_count
FROM dict_island di
WHERE di.dictionary_id = 1  -- ★★★ 修改为实际的 dictionary_id ★★★
GROUP BY di.island_inner_id
ORDER BY di.island_inner_id;

-- 查看某岛屿的具体单词
SELECT 
    di.island_inner_id,
    w.words,
    wm.part_of_speech,
    wm.chinese_translation
FROM dict_island di
JOIN dict_word_meanings dwm ON dwm.id = di.dict_word_meaning_id
JOIN words w ON w.id = dwm.word_id
JOIN words_meanings wm ON wm.id = dwm.meaning_id
WHERE di.dictionary_id = 1 AND di.island_inner_id = 1  -- ★★★ 修改参数 ★★★
ORDER BY dwm.sort_order;

