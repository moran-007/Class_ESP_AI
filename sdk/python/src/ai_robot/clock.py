"""Persisted board SNTP settings; never supplies the computer's wall clock."""
import re

from .errors import ProtocolError, UnsupportedCapability


def _server(value):
    if (not isinstance(value, str) or not 1 <= len(value) <= 128
            or not re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?', value)
            or any(not re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?', label)
                   for label in value.split('.'))):
        raise ValueError('server须为1～128字符的ASCII主机名或IPv4，不含URL、端口或空格')
    return value


class Clock:
    def __init__(self, robot):
        self._robot = robot

    @staticmethod
    def _status(value):
        try:
            for key in ('enabled', 'saved', 'valid', 'connected', 'sync_pending'):
                if type(value[key]) is not bool: raise ValueError(key)
            if type(value['timezone_minutes']) is not int or not -720 <= value['timezone_minutes'] <= 840:
                raise ValueError('timezone_minutes')
            _server(value['server'])
            if type(value['epoch']) is not int or not 0 <= value['epoch'] <= 2**63 - 1:
                raise ValueError('epoch')
            if type(value['uptime_ms']) is not int or not 0 <= value['uptime_ms'] <= 2**64 - 1:
                raise ValueError('uptime_ms')
            if not isinstance(value['error'], str): raise ValueError('error')
            if value['valid']:
                if (value['source'] != 'ntp' or value['epoch'] < 1700000000
                        or not isinstance(value['local'], str)
                        or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}', value['local'])):
                    raise ValueError('valid time')
            elif value['source'] != 'none' or value['epoch'] != 0 or value['local'] != '':
                raise ValueError('unsynchronized time')
        except (KeyError, TypeError, ValueError):
            raise ProtocolError('开发板clock回执格式或网络校时来源无效') from None
        return value

    def _request(self, operation, args=None):
        if self._robot._info.get('capabilities', {}).get('network_clock') is not True:
            raise UnsupportedCapability('当前固件不支持板端网络时间，需要network_clock能力')
        return self._status(self._robot._request(f'clock.{operation}', args))

    def configure(self, *, enabled=True, timezone_minutes=480, server='ntp.aliyun.com'):
        """Save board clock settings; enabling SNTP does not wait for a reply."""
        if type(enabled) is not bool: raise ValueError('enabled须为bool')
        if type(timezone_minutes) is not int or not -720 <= timezone_minutes <= 840:
            raise ValueError('timezone_minutes须为-720～840的整数分钟')
        return self._request('configure', dict(enabled=enabled, timezone_minutes=timezone_minutes,
                                               server=_server(server)))

    def status(self):
        """Read UTC epoch, offset local time and 64-bit boot uptime."""
        return self._request('status')

    def sync(self):
        """Queue another SNTP attempt; never sets time from this computer."""
        return self._request('sync')
