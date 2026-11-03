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
