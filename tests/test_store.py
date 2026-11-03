# -*- coding: utf-8 -*-
'''clan.store 存储地基的行为测试。

只通过构造参数与公开方法观察行为；每个用例用 tmp_path 建库，绝不碰 ~/.hoshino。
摆出现场（预置数据、旧主键旧表）时，写入走 upsert_page / set_meta，
需要绕过写入接口才能造出的状态（缺元信息的行、旧表结构）才用原生 SQL。
'''
import os
import sqlite3

from clan import store as store_module
from clan.store import ClanIndexStore

BATTLE_ID = '100'
RANKING_TIME = '2026-11-01 05:00:00'
BATTLE_NAME = '第100届'


def _execute(store, *statements):
    conn = sqlite3.connect(store.db_path)
    try:
        for sql, params in statements:
            conn.execute(sql, params)
        conn.commit()
    finally:
        conn.close()


def _seed_rows(store, rows):
    _execute(store, *[
        ('''INSERT INTO clan_rank
            (battle_id, battle_name, ranking_time, rank,
             clan_name, leader_name, damage)
            VALUES (?, ?, ?, ?, ?, ?, ?)''', row) for row in rows
    ])


def _seed_meta(store, meta):
    _execute(store, *[
        ('INSERT INTO clan_meta (key, value) VALUES (?, ?)', item)
        for item in meta.items()
    ])


def _new_store(tmp_path):
    return ClanIndexStore(db_path=str(tmp_path / 'clan_index.db'))


def test_creates_db_file_and_parent_directory(tmp_path):
    db_path = tmp_path / 'pcr_query' / 'clan_index.db'

    store = ClanIndexStore(db_path=str(db_path))

    assert os.path.isfile(db_path)
    assert store.db_path == str(db_path)


def test_default_db_path_lives_under_pcr_query(tmp_path):
    assert store_module.DEFAULT_DB_PATH == os.path.expanduser(
        '~/.hoshino/pcr_query/clan_index.db')


def test_building_the_same_db_twice_is_idempotent(tmp_path):
    db_path = str(tmp_path / 'clan_index.db')
    ClanIndexStore(db_path=db_path)

    store = ClanIndexStore(db_path=db_path)

    assert store.get_meta() == {}
    assert store.total() == 0
    assert store.latest_info()['row_count'] == 0


def test_empty_db_returns_empty_reads(tmp_path):
    store = _new_store(tmp_path)

    assert store.get_meta() == {}
    assert store.total() == 0
    assert store.latest_info() == {
        'battle_id': '',
        'battle_name': '',
        'ranking_time': '',
        'row_count': 0,
        'updated_at': '',
    }


def test_rows_without_meta_are_not_visible(tmp_path):
    store = _new_store(tmp_path)
    _seed_rows(store, [
        (BATTLE_ID, BATTLE_NAME, RANKING_TIME, 1, '某公会', '某会长', 123),
    ])

    assert store.get_meta() == {}
    assert store.total() == 0
    assert store.latest_info()['row_count'] == 0


def test_meta_without_rows_reports_existing_scope(tmp_path):
    store = _new_store(tmp_path)
    _seed_meta(store, {
        'battle_id': BATTLE_ID,
        'battle_name': BATTLE_NAME,
        'ranking_time': RANKING_TIME,
    })

    info = store.latest_info()

    assert store.total() == 0
    assert info['battle_id'] == BATTLE_ID
    assert info['battle_name'] == BATTLE_NAME
    assert info['ranking_time'] == RANKING_TIME
    assert info['row_count'] == 0


def test_total_and_latest_info_only_see_current_scope(tmp_path):
    store = _new_store(tmp_path)
    _seed_rows(store, [
        (BATTLE_ID, BATTLE_NAME, RANKING_TIME, 1, '一會', '甲', 100),
        (BATTLE_ID, BATTLE_NAME, RANKING_TIME, 2, '二會', '乙', 200),
        (BATTLE_ID, BATTLE_NAME, RANKING_TIME, 3, '三會', None, None),
        # 同届旧快照：不可见
        (BATTLE_ID, BATTLE_NAME, '2026-10-31 05:00:00', 4, '四會', '丁', 400),
        # 旧届：不可见
        ('99', '第99届', RANKING_TIME, 1, '五會', '戊', 500),
    ])
    _seed_meta(store, {
        'battle_id': BATTLE_ID,
        'battle_name': BATTLE_NAME,
        'ranking_time': RANKING_TIME,
        'row_count': '3',
        'updated_at': '2026-11-01 06:11:00',
    })

    assert store.total() == 3
    assert store.latest_info() == {
        'battle_id': BATTLE_ID,
        'battle_name': BATTLE_NAME,
        'ranking_time': RANKING_TIME,
        'row_count': 3,
        'updated_at': '2026-11-01 06:11:00',
    }


def test_get_meta_returns_every_stored_key(tmp_path):
    store = _new_store(tmp_path)
    _seed_meta(store, {
        'battle_id': BATTLE_ID,
        'battle_name': BATTLE_NAME,
        'ranking_time': RANKING_TIME,
        'row_count': '3',
        'updated_at': '2026-11-01 06:11:00',
    })

    assert store.get_meta() == {
        'battle_id': BATTLE_ID,
        'battle_name': BATTLE_NAME,
        'ranking_time': RANKING_TIME,
        'row_count': '3',
        'updated_at': '2026-11-01 06:11:00',
    }


def test_legacy_primary_key_table_is_rebuilt(tmp_path):
    db_path = str(tmp_path / 'clan_index.db')
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            '''CREATE TABLE clan_rank (
                battle_id TEXT NOT NULL,
                battle_name TEXT,
                ranking_time TEXT NOT NULL,
                rank INTEGER NOT NULL,
                clan_name TEXT NOT NULL,
                leader_name TEXT,
                damage INTEGER,
                PRIMARY KEY (battle_id, rank)
            )''')
        conn.execute(
            'CREATE TABLE clan_meta (key TEXT PRIMARY KEY, value TEXT)')
        conn.execute(
            '''INSERT INTO clan_rank
               (battle_id, battle_name, ranking_time, rank,
                clan_name, leader_name, damage)
               VALUES ('100', '第100届', '2026-10-01 05:00:00', 1, '旧會', '', 1)''')
        conn.commit()
    finally:
        conn.close()

    store = ClanIndexStore(db_path=db_path)
    _seed_rows(store, [
        (BATTLE_ID, BATTLE_NAME, '2026-10-31 05:00:00', 1, '旧一', '', 1),
        (BATTLE_ID, BATTLE_NAME, RANKING_TIME, 1, '新一', '', 2),
    ])

    # 旧主键 (battle_id, rank) 若不重建，第二次插入同一名次会撞主键
    conn = sqlite3.connect(store.db_path)
    try:
        rows = conn.execute('SELECT COUNT(*) FROM clan_rank').fetchone()[0]
    finally:
        conn.close()
    assert rows == 2  # 旧表的行没有搬过来，只留下重建后的两行


# ---------- 写入 ----------

def test_upsert_page_skips_rows_without_rank_or_clan_name(tmp_path):
    """整页写入跳过缺名次 / 缺公会名的行，返回值就是实际写入行数。"""
    store = _new_store(tmp_path)

    written = store.upsert_page(BATTLE_ID, BATTLE_NAME, RANKING_TIME, [
        {'rank': 1, 'clan_name': '一會', 'leader_name': '甲', 'damage': 100},
        {'rank': None, 'clan_name': '缺名次', 'leader_name': '乙', 'damage': 200},
        {'rank': 3, 'clan_name': '', 'leader_name': '缺公会名', 'damage': 300},
        {'rank': 4, 'clan_name': '四會'},
    ])
    store.set_meta(battle_id=BATTLE_ID, ranking_time=RANKING_TIME)

    assert written == 2
    assert store.total() == 2


def test_upsert_page_of_only_invalid_rows_writes_nothing(tmp_path):
    store = _new_store(tmp_path)

    written = store.upsert_page(BATTLE_ID, BATTLE_NAME, RANKING_TIME, [
        {'clan_name': '缺名次'},
        {'rank': 2},
    ])
    store.set_meta(battle_id=BATTLE_ID, ranking_time=RANKING_TIME)

    assert written == 0
    assert store.total() == 0


def test_upserting_the_same_page_twice_is_idempotent(tmp_path):
    """整页重复写入幂等：重抓同一页不会多出行。"""
    store = _new_store(tmp_path)
    page = [
        {'rank': 1, 'clan_name': '一會', 'leader_name': '甲', 'damage': 100},
        {'rank': 2, 'clan_name': '二會', 'leader_name': '乙', 'damage': 200},
    ]
    store.upsert_page(BATTLE_ID, BATTLE_NAME, RANKING_TIME, page)
    store.set_meta(battle_id=BATTLE_ID, ranking_time=RANKING_TIME)

    rewritten = store.upsert_page(BATTLE_ID, BATTLE_NAME, RANKING_TIME, page)

    assert rewritten == 2
    assert store.total() == 2


def test_meta_stays_untouched_while_a_write_is_unfinished(tmp_path):
    """写入未完成（meta 还没更新）时，对外仍只看旧届旧快照。"""
    store = _new_store(tmp_path)
    store.upsert_page('99', '第99届', '2026-10-01 05:00:00',
                      [{'rank': 1, 'clan_name': '旧會'}])
    store.set_meta(battle_id='99', battle_name='第99届',
                   ranking_time='2026-10-01 05:00:00', row_count='1')
    before = store.latest_info()

    store.upsert_page(BATTLE_ID, BATTLE_NAME, RANKING_TIME,
                      [{'rank': 1, 'clan_name': '新會'}])

    assert store.latest_info() == before
    assert store.total() == 1
    assert store.get_meta()['battle_id'] == '99'


def test_two_snapshots_of_the_same_battle_coexist(tmp_path):
    """同届两个快照共存：新快照只新增行，不把旧快照的行冲掉。"""
    store = _new_store(tmp_path)
    old_snapshot = '2026-10-31 05:00:00'
    store.upsert_page(BATTLE_ID, BATTLE_NAME, old_snapshot, [
        {'rank': 1, 'clan_name': '一會'},
        {'rank': 2, 'clan_name': '二會'},
    ])
    store.set_meta(battle_id=BATTLE_ID, battle_name=BATTLE_NAME,
                   ranking_time=old_snapshot)

    store.upsert_page(BATTLE_ID, BATTLE_NAME, RANKING_TIME, [
        {'rank': 1, 'clan_name': '三會'},
    ])

    # 旧快照仍是可见范围（meta 还没切换到新快照）
    assert store.total() == 2
    store.set_meta(battle_id=BATTLE_ID, ranking_time=RANKING_TIME)
    assert store.total() == 1
    # 切回旧快照，行还在 —— 说明新快照是新增而不是覆盖
    store.set_meta(battle_id=BATTLE_ID, ranking_time=old_snapshot)
    assert store.total() == 2


def test_prune_keeps_only_the_current_battle_and_snapshot(tmp_path):
    store = _new_store(tmp_path)
    old_battle_scope = ('99', '2026-10-01 05:00:00')
    old_snapshot = '2026-10-31 05:00:00'
    store.upsert_page(old_battle_scope[0], '第99届', old_battle_scope[1],
                      [{'rank': 1, 'clan_name': '旧届會'}])
    store.upsert_page(BATTLE_ID, BATTLE_NAME, old_snapshot,
                      [{'rank': 1, 'clan_name': '旧快照會'}])
    store.upsert_page(BATTLE_ID, BATTLE_NAME, RANKING_TIME, [
        {'rank': 1, 'clan_name': '一會'},
        {'rank': 2, 'clan_name': '二會'},
    ])
    store.set_meta(battle_id=BATTLE_ID, ranking_time=RANKING_TIME)

    removed = store.prune(BATTLE_ID, RANKING_TIME)

    assert removed == 2
    assert store.total() == 2
    store.set_meta(battle_id=old_battle_scope[0],
                   ranking_time=old_battle_scope[1])
    assert store.total() == 0
    store.set_meta(battle_id=BATTLE_ID, ranking_time=old_snapshot)
    assert store.total() == 0


def test_prune_of_an_unknown_scope_deletes_everything(tmp_path):
    store = _new_store(tmp_path)
    store.upsert_page(BATTLE_ID, BATTLE_NAME, RANKING_TIME,
                      [{'rank': 1, 'clan_name': '一會'}])

    removed = store.prune('999', '2026-12-01 05:00:00')

    assert removed == 1
    assert store.total() == 0


def test_set_meta_stores_every_value_as_text(tmp_path):
    store = _new_store(tmp_path)

    store.set_meta(battle_id='100', battle_name='第100届',
                   ranking_time='2026-11-01 05:00:00',
                   row_count=7500, updated_at='2026-11-01 06:11:00')

    assert store.get_meta() == {
        'battle_id': '100',
        'battle_name': '第100届',
        'ranking_time': '2026-11-01 05:00:00',
        'row_count': '7500',
        'updated_at': '2026-11-01 06:11:00',
    }
    assert store.latest_info()['row_count'] == 0


# ---------- 读取：关键词搜索 ----------

def _seed_current_scope(store, rows):
    """摆出「当前可见范围已有数据」的现场：写行 + 写当前届/快照的元信息。"""
    _seed_rows(store, [
        (BATTLE_ID, BATTLE_NAME, RANKING_TIME, rank, clan_name, leader, damage)
        for rank, clan_name, leader, damage in rows
    ])
    _seed_meta(store, {
        'battle_id': BATTLE_ID,
        'battle_name': BATTLE_NAME,
        'ranking_time': RANKING_TIME,
        'row_count': str(len(rows)),
    })


def test_search_matches_substring_and_orders_by_rank(tmp_path):
    """子串匹配公会名（不要求前缀），结果按名次升序。"""
    store = _new_store(tmp_path)
    _seed_current_scope(store, [
        (3, '807事务所', '丙', 300),
        (1, 'B服咸鱼', '甲', 100),
        (2, '深海水族馆事务所', '乙', 200),
    ])

    assert store.search('事务所') == [
        {'rank': 2, 'clan_name': '深海水族馆事务所',
         'leader_name': '乙', 'damage': 200},
        {'rank': 3, 'clan_name': '807事务所', 'leader_name': '丙', 'damage': 300},
    ]


def test_search_only_matches_the_clan_name_not_the_leader_name(tmp_path):
    """会长名不参与匹配；命中行的会长名照常返回。"""
    store = _new_store(tmp_path)
    _seed_current_scope(store, [
        (1, '一會', '事务所', 100),
        (2, '事务所二會', '乙', 200),
    ])

    assert store.search('事务所') == [
        {'rank': 2, 'clan_name': '事务所二會',
         'leader_name': '乙', 'damage': 200},
    ]


def test_search_keeps_the_best_ranks_when_truncated(tmp_path):
    """超过 limit 时只留名次最好的那些行。"""
    store = _new_store(tmp_path)
    _seed_current_scope(store, [
        (rank, f'咸鱼事务所{rank}号', '甲', rank * 100)
        for rank in range(1, 26)
    ])

    rows = store.search('事务所', limit=20)

    assert [row['rank'] for row in rows] == list(range(1, 21))


def test_count_matches_counts_every_hit_and_ignores_the_limit(tmp_path):
    """命中总数由 COUNT(*) 给出，不能用被 limit 截断的长度代替。"""
    store = _new_store(tmp_path)
    _seed_current_scope(store, [
        (rank, f'咸鱼事务所{rank}号', '甲', rank * 100)
        for rank in range(1, 26)
    ])

    assert len(store.search('事务所', limit=20)) == 20
    assert store.count_matches('事务所') == 25


def test_count_matches_of_exactly_the_limit_reports_no_truncation(tmp_path):
    """刚好 20 个命中：搜索返回 20 行，命中总数也是 20（不应提示截断）。"""
    store = _new_store(tmp_path)
    _seed_current_scope(store, [
        (rank, f'咸鱼事务所{rank}号', '甲', rank * 100)
        for rank in range(1, 21)
    ])

    assert len(store.search('事务所', limit=20)) == 20
    assert store.count_matches('事务所') == 20



def test_search_treats_percent_as_a_literal_char(tmp_path):
    """关键词里的 % 是普通字符：不会变成「匹配任意长」的通配符。"""
    store = _new_store(tmp_path)
    _seed_current_scope(store, [
        (1, '100%家族', '甲', 100),
        (2, '1000家族', '乙', 200),
        (3, '全都要', '丙', 300),
    ])

    assert [row['rank'] for row in store.search('100%')] == [1]
    assert [row['clan_name'] for row in store.search('%')] == ['100%家族']
    assert store.count_matches('100%') == 1


def test_search_treats_underscore_and_backslash_as_literal_chars(tmp_path):
    """关键词里的 _ 与 \\ 是普通字符：不会变成「匹配一个字符」或转义前缀。"""
    store = _new_store(tmp_path)
    _seed_current_scope(store, [
        (1, 'A_B', '甲', 100),
        (2, 'AXB', '乙', 200),
        (3, 'C\\D', '丙', 300),
        (4, 'CD', '丁', 400),
    ])

    assert [row['rank'] for row in store.search('A_B')] == [1]
    assert [row['rank'] for row in store.search('C\\D')] == [3]
    assert store.count_matches('A_B') == 1
    assert store.count_matches('\\') == 1


def test_search_only_sees_the_current_scope(tmp_path):
    """同届旧快照与旧届的行不参与搜索，也不计入命中总数。"""
    store = _new_store(tmp_path)
    _seed_current_scope(store, [(1, '咸鱼事务所', '甲', 100)])
    _seed_rows(store, [
        (BATTLE_ID, BATTLE_NAME, '2026-10-31 05:00:00', 1, '旧快照事务所', '乙', 1),
        ('99', '第99届', RANKING_TIME, 1, '旧届事务所', '丙', 1),
    ])

    assert [row['clan_name'] for row in store.search('事务所')] == ['咸鱼事务所']
    assert store.count_matches('事务所') == 1


# ---------- 读取：名次 ----------

def test_by_rank_returns_the_matching_row(tmp_path):
    store = _new_store(tmp_path)
    _seed_current_scope(store, [
        (219, '差一点', '甲', 1),
        (220, '刚好二百二', '乙', 220 * 100),
        (221, '多一点', '丙', 3),
    ])

    assert store.by_rank(220) == {
        'rank': 220, 'clan_name': '刚好二百二',
        'leader_name': '乙', 'damage': 22000,
    }


def test_by_rank_returns_none_for_a_rank_outside_the_table(tmp_path):
    store = _new_store(tmp_path)
    _seed_current_scope(store, [(1, '唯一的一會', '甲', 100)])

    assert store.by_rank(220) is None
    assert store.by_rank(0) is None
    assert store.by_rank(-1) is None


def test_by_rank_rejects_non_integers(tmp_path):
    """非整数输入当成「没有」，不抛异常（调用方会退化去按关键词搜）。"""
    store = _new_store(tmp_path)
    _seed_current_scope(store, [(1, '事务所', '甲', 100)])

    assert store.by_rank('事务所') is None
    assert store.by_rank('22a') is None
    assert store.by_rank(None) is None


def test_by_rank_rejects_values_beyond_the_integer_range(tmp_path):
    """超出 SQLite INTEGER 范围的数直接当「没有」，别让 sqlite3 抛 OverflowError。"""
    store = _new_store(tmp_path)
    _seed_current_scope(store, [(1, '一會', '甲', 100)])

    assert store.by_rank(2 ** 63) is None
    assert store.by_rank(10 ** 30) is None


def test_by_rank_only_sees_the_current_scope(tmp_path):
    store = _new_store(tmp_path)
    _seed_current_scope(store, [(1, '新的', '甲', 100)])
    _seed_rows(store, [
        (BATTLE_ID, BATTLE_NAME, '2026-10-31 05:00:00', 2, '旧快照', '乙', 1),
        ('99', '第99届', RANKING_TIME, 3, '旧届', '丙', 1),
    ])

    assert store.by_rank(2) is None
    assert store.by_rank(3) is None


# ---------- 读取：空关键词 / 缺元信息 ----------

def test_empty_keyword_finds_nothing(tmp_path):
    store = _new_store(tmp_path)
    _seed_current_scope(store, [(1, '事务所', '甲', 100)])

    assert store.search('') == []
    assert store.count_matches('') == 0


def test_reads_without_meta_return_nothing(tmp_path):
    """元信息缺失时返回空，而不是去猜一个届次。"""
    store = _new_store(tmp_path)
    _seed_rows(store, [
        (BATTLE_ID, BATTLE_NAME, RANKING_TIME, 1, '事务所', '甲', 100),
    ])

    assert store.search('事务所') == []
    assert store.count_matches('事务所') == 0
    assert store.by_rank(1) is None
