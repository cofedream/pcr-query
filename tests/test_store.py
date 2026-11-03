# -*- coding: utf-8 -*-
'''clan.store 存储地基的行为测试。

只通过构造参数与公开方法观察行为；每个用例用 tmp_path 建库，绝不碰 ~/.hoshino。
表里没有写入接口之前，测试用原生 SQL 摆出「库里已有数据」的现场。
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
