# -*- coding: utf-8 -*-
'''「查公会」的本地缓存：SQLite 存全服会战榜单，供子串搜索。

只依赖标准库，**不要 import nonebot / hoshino**，要能脱离 bot 单独跑。

数据量约 7500 行/届，%关键词% 全表 LIKE 在 SQLite 上是毫秒级，不用上 FTS。

约定：对外查询只看 clan_meta 里记录的「当前届 + 当前快照」。
刷新过程中新数据先写进表，但 meta 要等全部页抓完才更新，
所以抓一半失败时旧数据照常可用，也不会把残缺数据当成本届结果。
主键带上 ranking_time，是为了让同届的新快照只新增行、不覆盖旧快照的行——
否则日更的那两分钟里旧榜会一行行消失。
'''
import os
import sqlite3
from contextlib import contextmanager

DEFAULT_DB_PATH = os.path.expanduser('~/.hoshino/pcr_query/clan_index.db')

_SCHEMA = (
    '''CREATE TABLE IF NOT EXISTS clan_rank (
        battle_id    TEXT NOT NULL,
        battle_name  TEXT,
        ranking_time TEXT NOT NULL,
        rank         INTEGER NOT NULL,
        clan_name    TEXT NOT NULL,
        leader_name  TEXT,
        damage       INTEGER,
        PRIMARY KEY (battle_id, ranking_time, rank)
    )''',
    'CREATE TABLE IF NOT EXISTS clan_meta (key TEXT PRIMARY KEY, value TEXT)',
)


def _escape_like(text):
    '''把 LIKE 的通配符转义掉，关键词里的 % / _ 按普通字符处理。'''
    return text.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')


class ClanIndexStore:
    def __init__(self, db_path=None):
        path = db_path or DEFAULT_DB_PATH
        self.db_path = os.path.abspath(os.path.expanduser(path))
        parent = os.path.dirname(self.db_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with self._conn() as conn:
            self._migrate(conn)
            for sql in _SCHEMA:
                conn.execute(sql)

    @staticmethod
    def _migrate(conn):
        '''整理旧库：重建过期主键、删掉用不上的索引。

        这里只是一份可重建的缓存，重建后等下一次刷新即可，不做数据搬迁。
        '''
        # 搜索用的是 LIKE '%关键词%'，前导通配符走不了索引，这条索引白付写入成本
        conn.execute('DROP INDEX IF EXISTS idx_clan_rank_name')

        row = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='clan_rank'"
        ).fetchone()
        if not row:
            return
        normalized = ' '.join((row[0] or '').split())
        if 'PRIMARY KEY' in normalized and 'ranking_time, rank)' not in normalized:
            conn.execute('DROP TABLE clan_rank')

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ---------- 写入 ----------

    def upsert_page(self, battle_id, battle_name, ranking_time, rows):
        '''整页写入并 commit 一次，返回实际写入行数。'''
        values = []
        for row in rows or ():
            if row.get('rank') is None or not row.get('clan_name'):
                continue
            values.append((
                str(battle_id), battle_name or '', str(ranking_time),
                int(row['rank']), str(row['clan_name']),
                row.get('leader_name') or '', int(row.get('damage') or 0),
            ))
        if not values:
            return 0
        with self._conn() as conn:
            conn.executemany(
                '''INSERT OR REPLACE INTO clan_rank
                   (battle_id, battle_name, ranking_time,
                    rank, clan_name, leader_name, damage)
                   VALUES (?, ?, ?, ?, ?, ?, ?)''', values)
        return len(values)

    def set_meta(self, **kwargs):
        '''写 clan_meta；值统一按字符串存。'''
        if not kwargs:
            return
        with self._conn() as conn:
            conn.executemany(
                'INSERT OR REPLACE INTO clan_meta (key, value) VALUES (?, ?)',
                [(k, '' if v is None else str(v)) for k, v in kwargs.items()])

    def prune(self, battle_id, ranking_time):
        '''只保留最新一届 + 最新快照的行，返回删除行数。

        除了清掉旧届，也顺带清掉同一届里旧快照 / 上次抓取中断留下的残行。
        '''
        with self._conn() as conn:
            cur = conn.execute(
                'DELETE FROM clan_rank WHERE battle_id != ? OR ranking_time != ?',
                (str(battle_id), str(ranking_time)))
            return cur.rowcount

    # ---------- 读取 ----------

    def get_meta(self):
        with self._conn() as conn:
            rows = conn.execute('SELECT key, value FROM clan_meta').fetchall()
        return {row['key']: row['value'] for row in rows}

    def _current_scope(self):
        '''当前可见的 (battle_id, ranking_time)；表还没建立时返回 None。'''
        meta = self.get_meta()
        battle_id = meta.get('battle_id') or ''
        ranking_time = meta.get('ranking_time') or ''
        if not battle_id or not ranking_time:
            return None
        return battle_id, ranking_time

    def _match_clause(self, keyword):
        '''搜索条件：只匹配公会名，会长名不参与搜索（结果里仍然展示）。

        返回 (WHERE 片段, 参数)；关键词为空或表还没建立时返回 None。
        '''
        scope = self._current_scope()
        if not scope or not keyword:
            return None
        where = ("battle_id = ? AND ranking_time = ? "
                 "AND clan_name LIKE ? ESCAPE '\\'")
        return where, (*scope, f'%{_escape_like(keyword)}%')

    def search(self, keyword, limit=20):
        '''在公会名里做子串搜索，按名次升序，最多 limit 条。'''
        match = self._match_clause(keyword)
        if not match:
            return []
        where, params = match
        with self._conn() as conn:
            rows = conn.execute(
                f'''SELECT rank, clan_name, leader_name, damage FROM clan_rank
                    WHERE {where} ORDER BY rank LIMIT ?''',
                (*params, int(limit))).fetchall()
        return [dict(row) for row in rows]

    def count_matches(self, keyword):
        '''命中总数，用来区分「命中就这么多」和「只显示了前 N 个」。

        不能拿 search() 的长度当总数：那个长度被 limit 截断过。
        '''
        match = self._match_clause(keyword)
        if not match:
            return 0
        where, params = match
        with self._conn() as conn:
            return conn.execute(
                f'SELECT COUNT(*) FROM clan_rank WHERE {where}',
                params).fetchone()[0]

    def by_rank(self, rank):
        '''按名次精确取一行；没有则返回 None。'''
        scope = self._current_scope()
        if not scope:
            return None
        try:
            rank = int(rank)
        except (TypeError, ValueError):
            return None
        if rank < 0 or rank > 2 ** 63 - 1:  # 超出 SQLite INTEGER 范围，直接当没有
            return None
        with self._conn() as conn:
            row = conn.execute(
                '''SELECT rank, clan_name, leader_name, damage FROM clan_rank
                   WHERE battle_id = ? AND ranking_time = ? AND rank = ?''',
                (*scope, rank)).fetchone()
        return dict(row) if row else None

    def total(self):
        '''当前届 + 当前快照收录的公会数；表还没建立时返回 0。'''
        scope = self._current_scope()
        if not scope:
            return 0
        with self._conn() as conn:
            return conn.execute(
                '''SELECT COUNT(*) FROM clan_rank
                   WHERE battle_id = ? AND ranking_time = ?''',
                scope).fetchone()[0]

    def latest_info(self):
        '''当前届的概要，用于文案：届次名 + 条数 + 快照时间。'''
        meta = self.get_meta()
        battle_id = meta.get('battle_id') or ''
        ranking_time = meta.get('ranking_time') or ''
        row_count = 0
        if battle_id and ranking_time:
            with self._conn() as conn:
                row_count = conn.execute(
                    '''SELECT COUNT(*) FROM clan_rank
                       WHERE battle_id = ? AND ranking_time = ?''',
                    (battle_id, ranking_time)).fetchone()[0]
        return {
            'battle_id': battle_id,
            'battle_name': meta.get('battle_name') or '',
            'ranking_time': ranking_time,
            'row_count': row_count,
            'updated_at': meta.get('updated_at') or '',
        }
