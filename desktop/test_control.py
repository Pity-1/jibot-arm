"""不接实体串口，覆盖并发写入、停止、冻结动作及回复边界。"""
import threading
import unittest
from unittest.mock import Mock, patch

import jibot_controller as m


class ControlTest(unittest.TestCase):
    def setUp(self):
        self.port = m.Chuan_Kou()
        self.port.kou = Mock(is_open=True)
        self.port.kou.write.side_effect = self.write
        self.sent = []
        self.ack = 'A'
        self.cap = '@CAP:JIBOT-2!'
        self.ku = m.Dong_Zuo_Ku()
        mocks = patch.multiple(m, CHUAN_KOU=self.port, DONG_ZUO_KU=self.ku,
                               XU_LIE_TING=threading.Event(), TING_ZHI_ZHUANG_TAI={'ji_shu': 0})
        mocks.start()
        self.addCleanup(mocks.stop)

    def reply(self, text):
        self.port.ji_ri_zhi('[机械臂] ' + text)

    def write(self, data):
        cmd = data.decode()
        self.sent.append(cmd)
        if cmd == '$CAP!':
            self.reply(self.cap)
        elif cmd == '$DST!':
            self.reply('@STOP OK!')
        elif cmd.startswith('<G') and self.ack:
            self.reply(self.ack)

    def test_exact_ack(self):
        for self.ack in ('AAA', 'AAE', '@AUTO=OFF!', 'E', None):
            with self.subTest(ack=self.ack):
                r = m.xia_zai_bing_yun_xing(3, jian_ge=0, deng=0.05)
                self.assertEqual((r['sent'], r['acked'], r['executed']), (1, 0, False))
        self.assertFalse(any(c.startswith('$DG') for c in self.sent))

    def test_one_reply_one_job(self):
        waiting = threading.Event()
        self.ack = None
        original = self.port.deng_ying_da

        def wait(expected, *a, **k):
            if 'A' in expected:
                waiting.set()
            return original(expected, *a, **k)

        self.port.deng_ying_da = wait
        results = []
        t = threading.Thread(target=lambda: results.append(m.xia_zai_bing_yun_xing(0, 1, 0, 2)))
        t.start()
        self.assertTrue(waiting.wait(1))
        try:
            with self.assertRaisesRegex(RuntimeError, '串口任务'):
                m.xia_zai_bing_yun_xing(1, 1, 0, 0.05)
        finally:
            self.reply('A')
            t.join(3)
        self.assertTrue(results[0]['executed'])
        self.assertEqual([c for c in self.sent if c.startswith('$DG')], ['$DGS:0!'])
        self.assertEqual(sum(c.startswith('<G') for c in self.sent), 1)

    def test_stop_in_flight(self):
        self.ack = None
        waiting = threading.Event()
        self.port.kou.write.side_effect = lambda b: (self.write(b), waiting.set() if b.startswith(b'<G') else None)
        results = []
        t = threading.Thread(target=lambda: results.append(m.xia_zai_bing_yun_xing(3, 1, 0, 2)))
        t.start()
        self.assertTrue(waiting.wait(1))
        self.assertTrue(m.ting_zhi_qing_qiu()['confirmed'])
        t.join(3)
        self.assertTrue(results[0]['stopped'])
        self.assertEqual([c[:6] for c in self.sent], ['$CAP!', '<G0003', '$DST!'])

    def test_frozen_frames(self):
        expected = [m._dong_zuo_bao(h) for h in range(3, 8)]

        def swap(data):
            self.write(data)
            if data.startswith(b'<G0003'):
                self.ku.yi_dong_dong_zuo(3, 1)

        self.port.kou.write.side_effect = swap
        self.assertTrue(m.xia_zai_bing_yun_xing(3, 1, 0)['executed'])
        self.assertEqual([x for x in self.sent if x.startswith('<G')], expected)
        self.assertFalse(m.xia_zai_bing_yun_xing(3, 1, 0)['ok'])

    def test_old_firmware_and_probe(self):
        self.cap = 'AAA'
        with self.assertRaisesRegex(RuntimeError, 'JIBOT-2'):
            m.du_hui_dong_zuo_zu(3, 7)
        self.assertEqual(self.sent, ['$CAP!'])
        self.cap = '@CAP:JIBOT-2!'
        with patch.object(self.port, 'shou_ji_hang', return_value=['module:Jibot1-32(HAL)']):
            self.assertTrue(m.jian_cha_gu_jian()['ok'])
        self.assertEqual(self.sent[-2:], ['$CAP!', '$DRS!'])

    def test_status_requires_module(self):
        with patch.object(self.port, 'shou_ji_hang', return_value=[]):
            with self.assertRaisesRegex(RuntimeError, '模块'):
                m.jian_cha_gu_jian()

    def test_compare_id_time_and_range(self):
        frame = m._dong_zuo_bao(3).replace('<', '{').replace('>', '}')
        with patch.object(m, 'du_hui_dong_zuo_zu', return_value={}) as read:
            r = m.bi_dui_dong_zuo_zu(7, 3)
            read.assert_called_with(3, 7)
            self.assertEqual((r['checked'], len(r['diff'])), (5, 5))
            read.return_value = {3: frame.replace('#000', '#005')}
            self.assertTrue(m.bi_dui_dong_zuo_zu(3, 3)['diff'])
            read.return_value = {3: frame}
            with patch.dict(self.ku.dong_zuo_zu[3]['slots'][0], {'id': 2}):
                self.assertTrue(m.bi_dui_dong_zuo_zu(3, 3)['diff'])
            read.return_value = {3: frame.replace('T1000', 'T1200', 1)}
            item = m.bi_dui_dong_zuo_zu(3, 3)['diff'][0]['butong'][0]
            self.assertEqual((item['ben_time'], item['xia_time']), (1000, 1200))

    def test_sequence_preflight_and_repeat(self):
        with self.assertRaisesRegex(ValueError, '第 2 步'):
            m.yun_xing_xu_lie([{'action': 1}, {'action': '不存在的动作'}])
        self.assertFalse(self.sent)
        with patch.object(m, '_xu_lie_deng', return_value=False):
            m.yun_xing_xu_lie([{'action': 1, 'times': 3, 'gap': 0, 'wait': 0}])
        self.assertEqual(self.sent.count('$DGS:1!'), 3)
        self.assertEqual(m._bao_shi_chang_ms('#000P1000T0100!'), 400)

    def test_group_error_cancels_next_step(self):
        def fail(data):
            self.write(data)
            if data.startswith(b'$DGT:'):
                self.reply('@GroupError!')
        self.port.kou.write.side_effect = fail
        steps = m.yun_xing_xu_lie([{'action': '左抓', 'gap': 0}, {'action': '前放'}])
        self.assertEqual(steps[-1]['state'], '执行失败')
        self.assertEqual(self.sent[-1], '$DST!')
        self.assertFalse(any(x.startswith('<G0018') for x in self.sent))

    def test_busy_sequence_preserves_stop(self):
        m.XU_LIE_TING.set()
        with m.CHUAN_KOU_REN_WU_SUO:
            with self.assertRaisesRegex(RuntimeError, '串口任务'):
                m.xu_lie_hou_tai([{'action': 1}])
        self.assertTrue(m.XU_LIE_TING.is_set())
        self.assertFalse(self.sent)

    def test_pending_stop_blocks_restart(self):
        entered, done = threading.Event(), threading.Event()
        original = self.port.deng_ying_da

        def wait(expected, *a, **k):
            if '@STOP OK!' in expected:
                entered.set()
                done.wait(2)
            return original(expected, *a, **k)

        self.port.deng_ying_da = wait
        t = threading.Thread(target=m.ting_zhi_qing_qiu)
        t.start()
        self.assertTrue(entered.wait(1))
        try:
            with self.assertRaisesRegex(RuntimeError, '停止'):
                m.yun_xing_dong_zuo(3, 7)
        finally:
            done.set()
            t.join(3)
        self.assertEqual(self.sent, ['$DST!'])

    def test_invalid_axes_cancel_before_first_write(self):
        for field, value in (('id', 4), ('pwm', 0), ('pwm', 2501)):
            with self.subTest(field=field, value=value):
                with patch.dict(self.ku.dong_zuo_zu[7]['slots'][5], {field: value}):
                    with self.assertRaisesRegex(ValueError, 'G0007'):
                        m.xia_zai_dong_zuo(3, 0)
                self.assertFalse(self.sent)

    def test_readback_requires_line_per_slot(self):
        frame = m._dong_zuo_bao(3).replace('<', '{').replace('>', '}')
        def receive(chunks):
            def read(size):
                if chunks:
                    return chunks.pop(0)
                self.port._ting = True
                return b''
            self.port._ting = False
            self.port.kou.read.side_effect = read
            self.port._du_shu_xian_cheng()

        def query(chunks):
            self.port.kou.write.side_effect = lambda b: receive(chunks) if b.startswith(b'$PTG') else self.write(b)
            return m.du_hui_dong_zuo_zu(3, 4)

        self.assertEqual(query([frame.encode()+b'\r', b'\n\r\n']), {3: frame})
        self.assertEqual(query([b'\r\n\r\n']), {})
        with self.assertRaisesRegex(RuntimeError, '读回'):
            query([frame.encode()+b'\r\n'])
        with self.assertRaisesRegex(RuntimeError, '读回'):
            query([b'\r\n', frame.encode()+b'\r\n'])

    def test_log_rollover(self):
        for _ in range(5000):
            self.reply('x')
        old = self.port.qu_ri_zhi()
        self.assertLessEqual(len(old['log']), 1000)
        pos = self.port.shou_hang_biao()
        self.reply('A')
        self.assertEqual(len(self.port.qu_ri_zhi(old['next'])['log']), 1)
        self.assertEqual(self.port.deng_ying_da(('A',), qi_shi=pos)[0], 'A')


if __name__ == '__main__':
    unittest.main()
