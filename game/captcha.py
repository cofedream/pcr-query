# -*- coding: utf-8 -*-
'''二次验证的过码链：先自动过码，不行再私聊超管，用 /pcrval 回填。

整条链分三段，每段都留了注入口，所以它能脱离 bot 与网络单独跑：

    自动过码 AutoSolver    fetch / sleep 可注入（默认走 aiorequests + asyncio.sleep）
    等人回填 ValidateSlot  clock / sleep / timeout 可注入（默认 monotonic + 1 秒轮询）
    私聊超管 notify        由入口注入（逐个私聊 SUPERUSERS，**返回发出去的条数**）

本模块只依赖标准库，也**不在顶层** import pcrclient（那要 msgpack / pycryptodome）：
pytest 因此能拿假时钟把「等 10 分钟超时」跑成瞬时的。

两条硬规矩：

- validate 是密码级的东西，日志只打 gt / challenge / userid，validate 一律不落日志。
- 过码失败必须让**这一次登录**干净地失败，不能挂在原地等一个永远不来的回填：
  没人收得到链接（超管列表为空 / 私聊全失败）时立刻认输，等回填最多 10 分钟。
'''
import asyncio
import json
import time
from urllib.parse import quote

# 在线解验证码的页面。**只有**这一个入口：不再迁本地 /geetest 页面，所以不需要
# Quart / jinja2 / public_address，也不需要服主有公网 IP。
ONLINE_URL_HEAD = 'https://cc004.github.io/geetest/geetest.html'
ONLINE_URL_QUERY = '?captcha_type=1&challenge={challenge}&gt={gt}&userid={userid}&gs=1'

# 第三方自动过码队列
QUEUE_ROOT = 'https://pcrd.tencentbot.top'
QUEUE_HEADERS = {'Content-Type': 'application/json',
                 'User-Agent': 'pcr_query/1.0.0'}

AUTO_SOLVE_ROUNDS = 5        # 交几轮挑战给打码队列
AUTO_SOLVE_POLLS = 10        # 每轮最多轮询几次结果
AUTO_SOLVE_QUEUE_ROUND = 1   # 每轮开头先等一下，别把队列打爆
AUTO_SOLVE_RUNNING_SLEEP = 5  # 队列说「in running」时等多久再看
QUEUE_MAX_SLOTS = 3          # 排队等待按 min(队列长度, 3) * 10 秒封顶

WAIT_TIMEOUT = 600           # 等超管回填最多 10 分钟（旧实现是无限等）
POLL_INTERVAL = 1.0          # 等回填时的轮询间隔

_VALIDATE_COMMAND = 'pcrval'


class CaptchaError(Exception):
    '''过码没成功。入口会把它翻成 ApiException，让这一次登录干净地失败。'''


class CaptchaTimeout(CaptchaError):
    '''等超管回填超时（或压根没在等）。'''


class CaptchaUndeliverable(CaptchaError):
    '''没人收得到验证链接：SUPERUSERS 为空，或者私聊全部失败。'''


def _escape(value):
    '''gt / challenge / userid 都是十六进制串，但仍然转义：拼接不能靠运气。'''
    return quote('' if value is None else str(value), safe='')


def online_query(gt, challenge, userid):
    '''在线验证页面的查询串；单拎出来是因为「链接被截断时手动拼接」也要用它。'''
    return ONLINE_URL_QUERY.format(gt=_escape(gt),
                                   challenge=_escape(challenge),
                                   userid=_escape(userid))


def build_online_url(gt, challenge, userid):
    '''私聊超管时给的在线解验证码链接。'''
    return ONLINE_URL_HEAD + online_query(gt, challenge, userid)


def build_renew_url(gt, challenge, userid):
    '''把挑战交给自动过码队列，返回排队凭证 uuid。'''
    return QUEUE_ROOT + '/geetest_renew' + online_query(gt, challenge, userid)


def build_check_url(uuid):
    '''查询某次自动过码的进度。'''
    return f'{QUEUE_ROOT}/check/{uuid}'


def queue_wait_seconds(queue_num):
    '''按队列长度等多久：min(队列长度, 3) * 10 秒（沿用旧实现的取值）。'''
    try:
        slots = int(queue_num)
    except (TypeError, ValueError):
        return 0
    return max(0, min(slots, QUEUE_MAX_SLOTS)) * 10


def build_request_message(gt, challenge, userid):
    '''私聊超管的文案：在线链接、被截断时怎么拼、以及怎么把 validate 发回来。'''
    return (
        'pcr 游戏账号登录需要验证码，请打开下面链接完成验证：\n'
        f'{build_online_url(gt, challenge, userid)}\n'
        f'如果链接被截断，请手动拼上这一段：{online_query(gt, challenge, userid)}\n'
        '解完后把第一行 validate= 后面的内容，用 /pcrval <内容> 发给我。'
    )


def parse_validate(text):
    '''从一条消息里取出回填的 validate。

    `/pcrval xxxx` 与 `pcrval xxxx` 两种写法都认；不是回填指令、或者后面是空的，
    返回 None（调用方应当静默忽略）。
    '''
    body = '' if text is None else str(text).strip()
    lowered = body.lower()
    for head in ('/' + _VALIDATE_COMMAND, _VALIDATE_COMMAND):
        if not lowered.startswith(head):
            continue
        rest = body[len(head):]
        # pcrvalxyz 这种既不是指令也不该被当成回填
        if rest and not rest[0].isspace():
            continue
        return rest.strip() or None
    return None


class ValidateSlot:
    '''「正在等超管回填 validate」的槽位。

    三个职责，也是三个接缝：

    - `waiting`：等码期间的标志。别的查询看到它就是「账号正在等验证码」，
      立刻失败，不去排队等锁。
    - `offer()`：收下 /pcrval 的回填；没在等码时返回 False。
    - `wait()`：等回填，超时抛 CaptchaTimeout 并清掉等码状态。

    时钟与 sleep 可注入，所以 pytest 里「等 10 分钟」是瞬时的。
    '''

    def __init__(self, timeout=WAIT_TIMEOUT, poll_interval=POLL_INTERVAL,
                 clock=None, sleep=None):
        self.timeout = timeout
        self.poll_interval = poll_interval
        self._clock = clock or time.monotonic
        self._sleep = sleep or asyncio.sleep
        self._deadline = None
        self._validate = None

    @property
    def waiting(self):
        return self._deadline is not None

    def begin(self):
        '''打开（或重新打开）等码窗口：清掉上一个回填值，从这里重新计时。

        自动过码阶段就该 begin() 一次（标志先立起来，别人才会快速失败），
        切到人工过码时再 begin() 一次 —— 自动过码花掉的时间不占人工的额度。
        '''
        self._validate = None
        self._deadline = self._clock() + self.timeout

    def offer(self, validate):
        '''收下回填；没在等码、或者回填是空的，返回 False。'''
        if self._deadline is None or not validate:
            return False
        self._validate = validate
        return True

    def end(self):
        self._deadline = None
        self._validate = None

    async def wait(self):
        '''等回填；超时抛 CaptchaTimeout（顺手把等码状态清掉）。'''
        if self._deadline is None:
            raise CaptchaTimeout('当前没有在等验证码')
        while self._validate is None:
            if self._clock() >= self._deadline:
                self.end()
                raise CaptchaTimeout(
                    f'等验证码超时（超过 {int(self.timeout)} 秒没人回填 /pcrval）')
            await self._sleep(self.poll_interval)
        validate, self._validate = self._validate, None
        return validate


async def _default_fetch(url):
    '''取一次打码队列接口的 JSON；只有真机上会走到。'''
    from .aiorequests import get  # 延迟导入：本模块要能脱离 requests 被测试
    response = await get(url=url, headers=QUEUE_HEADERS)
    return json.loads(await response.content)


class AutoSolver:
    '''自动过码：把挑战交给打码队列，最多试 rounds 轮。

    solve() 解出来返回 (challenge, gt_user_id, validate)，解不出来返回 None ——
    **不抛异常**：自动过码只是第一道，失败要能顺滑地落到「私聊超管」那一步。
    '''

    def __init__(self, fetch=None, sleep=None, rounds=AUTO_SOLVE_ROUNDS,
                 log=None):
        self._fetch = fetch or _default_fetch
        self._sleep = sleep or asyncio.sleep
        self._rounds = rounds
        self._log = log or (lambda message: None)

    async def solve(self, gt, challenge, gt_user_id):
        for attempt in range(1, self._rounds + 1):
            self._log(f'自动过码：第 {attempt}/{self._rounds} 轮，gt={gt} '
                      f'challenge={challenge} userid={gt_user_id}')
            try:
                await self._sleep(AUTO_SOLVE_QUEUE_ROUND)
                uuid = await self._renew(gt, challenge, gt_user_id)
                solved = await self._poll(uuid)
                if solved:
                    self._log(f'自动过码成功：uuid={uuid}')
                    return solved
            except Exception as e:  # 打码服务挂了也只是这一轮没成，别炸掉登录
                self._log(f'自动过码第 {attempt} 轮出错：{type(e).__name__} {e}')
        self._log('自动过码多轮未成功，改人工过码')
        return None

    async def _renew(self, gt, challenge, gt_user_id):
        response = await self._fetch(build_renew_url(gt, challenge, gt_user_id))
        uuid = (response or {}).get('uuid')
        if not uuid:
            raise RuntimeError(f'打码队列没有返回 uuid：{response}')
        return uuid

    async def _poll(self, uuid):
        for _ in range(AUTO_SOLVE_POLLS):
            response = await self._fetch(build_check_url(uuid)) or {}
            if 'queue_num' in response:
                wait = queue_wait_seconds(response['queue_num'])
                self._log(f'自动过码排队中：queue_num={response["queue_num"]}，'
                          f'等 {wait} 秒')
                await self._sleep(wait)
                continue
            info = response.get('info')
            if isinstance(info, dict) and info.get('validate'):
                return (info.get('challenge'), info.get('gt_user_id'),
                        info['validate'])
            if isinstance(info, str):
                if info in ('fail', 'url invalid'):
                    self._log(f'自动过码失败：{info}')
                    return None
                if info == 'in running':
                    await self._sleep(AUTO_SOLVE_RUNNING_SLEEP)
                    continue
            # 其它形状：当作还没好，继续轮询
        return None


class CaptchaVerifier:
    '''pcrclient 认的过码回调：自动过码 → 私聊超管 → 等 /pcrval 回填。

    notify 是入口注入的异步回调（私聊所有超管），**返回值是成功发出的条数**：
    0 表示没人收得到，这时立刻认输 —— 绝不等一个永远不会来的 validate。
    '''

    def __init__(self, notify, slot=None, solver=None, log=None):
        self._notify = notify
        self.slot = slot if slot is not None else ValidateSlot()
        self._log = log or (lambda message: None)
        self._solver = solver if solver is not None else AutoSolver(log=log)

    async def __call__(self, gt, challenge, gt_user_id):
        # 先立起「正在过码」：自动过码期间别的查询也该立刻收到「正在等验证码」
        self.slot.begin()
        try:
            solved = await self._solver.solve(gt, challenge, gt_user_id)
            if solved:
                return solved

            self._log(f'改人工过码：gt={gt} challenge={challenge} '
                      f'userid={gt_user_id}')
            # 换人来解：重开一个窗口，自动过码花掉的时间不算在人工头上
            self.slot.begin()
            delivered = await self._notify(
                build_request_message(gt, challenge, gt_user_id))
            if not delivered:
                raise CaptchaUndeliverable(
                    '没有可私聊的超管（SUPERUSERS 为空或私聊全部失败），'
                    '没人能回填验证码')

            validate = await self.slot.wait()
            return challenge, gt_user_id, validate
        finally:
            self.slot.end()
