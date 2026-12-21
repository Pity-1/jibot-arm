# -*- coding: utf-8 -*-
"""命令行工具的离线回归。运行 python -B -m unittest test_cli。"""
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import download_actions as xz
import jibot_controller as ui
import set_servo_id
import diagnostics


class Gong_Ju_Ce_Shi(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.mu_lu = Path(tmp.name)
        self.ini = self.mu_lu / 'actions.ini'
        self.ini.write_bytes(Path(ui.DONG_ZUO_INI).read_bytes())
        self.zhen = xz.du_ini(self.ini)
        self.kou = Mock()
        self.ming_ling = []
        self.kou.write.side_effect = lambda b: self.ming_ling.append(b.decode('ascii'))
        self.cap = '@CAP:JIBOT-2!'
        self.drs = 'module:Jibot1-32(HAL)\r\n'
        self.jiu = '\r\n' * len(self.zhen)
        self.ack = 'A'
        for p in (patch('serial.Serial', return_value=self.kou),
                  patch('serial.tools.list_ports.comports', side_effect=AssertionError('禁止枚举实机')),
                  patch('time.sleep'), patch('builtins.input', return_value=''),
                  patch.object(xz, '__file__', str(self.mu_lu / 'download_actions.py')),
                  patch.object(xz, 'du_shou', side_effect=self.hui_bao),
                  patch('sys.stdout', new=io.StringIO())):
            p.start()
            self.addCleanup(p.stop)

    def hui_bao(self, *args, **kwargs):
        if not self.ming_ling:
            return ''
        cmd = self.ming_ling[-1]
        if cmd == '$CAP!':
            return self.cap
        if cmd == '$DRS!':
            return self.drs
        if cmd.startswith('$PTG:'):
            xie = [c for c in self.ming_ling if c.startswith('<G')]
            if not xie:
                return self.jiu
            return ''.join('{' + c[1:-1] + '}\r\n' for c in xie)
        return self.ack

    def xia_zai(self, *args):
        self.ming_ling.clear()
        with patch.object(sys, 'argv', ['cli', str(self.ini), '--port', 'MOCK', *args]):
            return xz.main()

    def test_dry(self):
        self.assertEqual(self.xia_zai('--dry'), 0)
        xz.serial.Serial.assert_not_called()

    def test_reordered_or_missing_mapping(self):
        ku = ui.Dong_Zuo_Ku(dong_zuo_lu=str(self.ini))
        ku.yi_dong_dong_zuo(3, 1)
        ku.bao_cun_dong_zuo()
        self.assertNotEqual(self.xia_zai(), 0)
        self.ini.write_text('G0003={G0003#000P1500T1000!}\n', encoding='utf-8')
        self.assertNotEqual(self.xia_zai(), 0)
        xz.serial.Serial.assert_not_called()

    def test_old_firmware(self):
        self.cap = ''
        self.assertNotEqual(self.xia_zai('--no-beifen'), 0)
        self.assertEqual(self.ming_ling, ['$CAP!'])
        self.ming_ling.clear()
        with patch.object(sys, 'argv', ['diagnostics', 'MOCK']), patch.object(diagnostics, 'du_shou', return_value=b''):
            self.assertNotEqual(diagnostics.main(), 0)
        self.assertEqual(self.ming_ling, ['$CAP!'])

    def test_silent_or_wrong_module(self):
        for self.drs in ('', 'module:other\r\n'):
            self.assertNotEqual(self.xia_zai(), 0)
            self.assertEqual(self.ming_ling, ['$CAP!', '$DRS!'])

    def test_missing_or_partial_backup(self):
        for self.jiu in ('', '\r\n' * (len(self.zhen) - 1), '@PTG E!\r\n',
                         '{G0001#000P1500T1000!}' + '\r\n' * len(self.zhen)):
            self.assertNotEqual(self.xia_zai(), 0)
            self.assertFalse(any(c.startswith('<G') for c in self.ming_ling))
            self.assertFalse(list(self.mu_lu.glob('actions-backup-*.txt')))

    def test_empty_slots_and_exact_ack(self):
        self.assertEqual(self.xia_zai(), 0)
        self.assertEqual(sum(c.startswith('<G') for c in self.ming_ling), len(self.zhen))
        self.assertEqual(len(list(self.mu_lu.glob('actions-backup-*.txt'))), 1)
        for self.ack in ('AAA', '@AUTO=OFF!', 'AAE', 'E', '', 'A\r\nA'):
            self.assertNotEqual(self.xia_zai('--no-beifen'), 0)
            self.assertEqual(sum(c.startswith('<G') for c in self.ming_ling), 1)

    def test_mixed_empty_and_full_slots(self):
        group = '{G0001#000P1000T0200!}'
        self.assertTrue(xz.hui_bao_wan_zheng('\r\n' + group + '\r\n\r\n', 0, 2))
        self.assertFalse(xz.hui_bao_wan_zheng(group + '\r\n\r\n', 0, 2))
        self.assertFalse(xz.hui_bao_wan_zheng('\r\n' + group, 0, 1))
        self.assertFalse(xz.hui_bao_wan_zheng('\r\n@PTG E!\r\n', 0, 1))

    def test_post_write_mismatch(self):
        def wrong_time(*args, **kwargs):
            return self.hui_bao().replace('T1000!', 'T1001!', 1)
        xz.du_shou.side_effect = wrong_time
        self.assertEqual(self.xia_zai(), 2)

    def test_diagnostics_read_only(self):
        self.jiu = ''.join('{' + xz.gou_zhen(h, cao)[1:-1] + '}\r\n' for h, cao in self.zhen.items())
        def status(*args, **kwargs):
            if self.ming_ling and self.ming_ling[-1].endswith('PID!'):
                return self.ming_ling[-1].encode('ascii')
            return self.hui_bao().encode('ascii')
        with patch.object(sys, 'argv', ['diagnostics', 'MOCK']), patch.object(diagnostics, 'du_shou', side_effect=status):
            self.assertEqual(diagnostics.main(), 0)
        self.assertIn('一个都没扫到', sys.stdout.getvalue())
        self.assertTrue(all(c in ('$CAP!', '$DRS!', '$VSTA!') or c.startswith('$PTG:')
                            or c.endswith('PID!') for c in self.ming_ling))

    def test_id_skip_existing_ids_and_motion(self):
        def read_id(*args, **kwargs):
            if not self.ming_ling:
                return b''
            cmd = self.ming_ling[-1]
            if cmd == '$CAP!':
                return self.cap.encode('ascii')
            return (cmd + cmd[:5]).encode('ascii')
        with patch.object(sys, 'argv', ['set_servo_id', 'MOCK']), patch.object(set_servo_id, 'du_shou', side_effect=read_id):
            self.assertEqual(set_servo_id.main(), 0)
        self.assertEqual(self.ming_ling, ['$CAP!'] + ['#%03dPID!' % i for i in range(6)])

    def test_id_no_response(self):
        with patch.object(sys, 'argv', ['set_servo_id', 'MOCK']), patch.object(set_servo_id, 'du_shou', return_value=b''):
            self.assertNotEqual(set_servo_id.main(), 0)
        self.assertFalse(any('PID' in cmd and len(cmd) > 8 for cmd in self.ming_ling))

    def test_id_echo(self):
        for reply in ('', '#001PID!', '#001PID!#000P', '#001P1500T1000!', '#001P#001P'):
            self.assertFalse(set_servo_id.id_ying_da(reply, 1))
        self.assertTrue(set_servo_id.id_ying_da('#001PID!#001P', 1))
        self.assertTrue(set_servo_id.id_ying_da('#001P!', 1))

    def test_id_confirm(self):
        with patch.object(set_servo_id, 'fa', side_effect=['#001PID!', '#000P']) as fa:
            self.assertFalse(set_servo_id.gai_yi_zhi(self.kou, 1))
            self.assertEqual(fa.call_count, 2)
        with patch.object(set_servo_id, 'fa', side_effect=['#001PID!', '#000P', '#000PID001!', '#001PID!#001P']), \
                patch('builtins.input', return_value='001'):
            self.assertTrue(set_servo_id.gai_yi_zhi(self.kou, 1))

    def test_id_needs_readback(self):
        with patch.object(set_servo_id, 'fa', side_effect=['#001PID!', '#000P', '#000PID001!', '#001PID!']) as fa, \
                patch('builtins.input', return_value='001'):
            self.assertFalse(set_servo_id.gai_yi_zhi(self.kou, 1))
            self.assertEqual([x.args[1] for x in fa.call_args_list],
                             ['#001PID!', '#000PID!', '#000PID001!', '#001PID!'])


if __name__ == '__main__':
    unittest.main()
