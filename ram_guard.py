#!/usr/bin/env python
# -*- coding: utf-8 -*-
import sys
import os
import json
import subprocess
import time

ACTION = sys.argv[1] if len(sys.argv) > 1 else "check"

PROTECTED_APPS = {
    'com.webos.app.fullhome',
    'com.webos.app.inputcommon',
    'com.webos.app.screensaver',
    'com.webos.app.voice',
    'com.doom.launcher',
    'none'
}

APP_NAMES = {
    'youtube.leanback.v4': 'YouTube',
    'netflix': 'Netflix',
    'com.webos.app.browser': 'Przegladarka WWW / Web Browser',
    'airplay': 'Apple AirPlay',
    'org.webosbrew.hbchannel': 'Homebrew Channel',
    'com.lzdoom': 'LZDoom (stary proces)',
    'org.webosbrew.crispy-doom': 'Crispy Doom (stary proces)'
}

def get_meminfo():
    avail_mb = 0
    total_mb = 0
    free_mb = 0
    try:
        with open('/proc/meminfo', 'r') as f:
            for line in f:
                if line.startswith('MemAvailable:'):
                    avail_mb = int(line.split()[1]) // 1024
                elif line.startswith('MemTotal:'):
                    total_mb = int(line.split()[1]) // 1024
                elif line.startswith('MemFree:'):
                    free_mb = int(line.split()[1]) // 1024
    except Exception:
        pass
    if avail_mb == 0 and free_mb > 0:
        avail_mb = free_mb + 100
    return total_mb, avail_mb

def check_ram():
    out = "{}"
    devnull = open(os.devnull, 'wb')
    try:
        out = subprocess.check_output(['luna-send', '-n', '1', 'luna://com.webos.applicationManager/running', '{}'], stderr=devnull)
    except Exception:
        out = "{}"
    finally:
        devnull.close()

    try:
        data = json.loads(out)
    except Exception:
        data = {}

    running = data.get('running', [])
    apps = []

    for app in running:
        app_id = str(app.get('id', ''))
        if not app_id:
            continue
        if app_id in PROTECTED_APPS or app_id.startswith('com.webos.app.hdmi') or app_id.startswith('com.webos.service'):
            continue
        pid = str(app.get('processid', ''))
        rss_mb = 0
        if pid and os.path.exists('/proc/' + pid + '/status'):
            try:
                with open('/proc/' + pid + '/status', 'r') as f:
                    for line in f:
                        if line.startswith('VmRSS:'):
                            rss_mb = int(line.split()[1]) // 1024
                            break
            except Exception:
                pass
        title = APP_NAMES.get(app_id, app_id)
        apps.append({'id': app_id, 'pid': pid, 'title': title, 'rss_mb': rss_mb})

    # Also check for rogue lzdoom or crispy-doom processes not registered in appManager
    for comm in ['lzdoom', 'crispy-doom']:
        try:
            devnull = open(os.devnull, 'wb')
            pids = subprocess.check_output(['pidof', comm], stderr=devnull).strip().split()
            devnull.close()
            for p in pids:
                p_str = str(p.decode('utf-8') if hasattr(p, 'decode') else p)
                if not any(a.get('pid') == p_str for a in apps):
                    rss = 0
                    try:
                        with open('/proc/' + p_str + '/status', 'r') as f:
                            for line in f:
                                if line.startswith('VmRSS:'):
                                    rss = int(line.split()[1]) // 1024
                                    break
                    except Exception:
                        pass
                    apps.append({'id': comm, 'pid': p_str, 'title': comm + ' (proces w tle)', 'rss_mb': rss})
        except Exception:
            pass

    total_mb, avail_mb = get_meminfo()
    return {
        'status': 'ok',
        'mem_total_mb': total_mb,
        'mem_available_mb': avail_mb,
        'apps': apps
    }

def clean_ram(target_ids):
    closed = []
    devnull = open(os.devnull, 'wb')
    for app_id in target_ids:
        app_id = app_id.strip()
        if not app_id or app_id in PROTECTED_APPS:
            continue
        # Close via luna-send
        try:
            subprocess.call(['luna-send', '-n', '1', 'luna://com.webos.applicationManager/closeByAppId', json.dumps({'id': app_id})], stdout=devnull, stderr=devnull)
            closed.append(app_id)
        except Exception:
            pass
        # Kill if it's a process name
        try:
            subprocess.call(['killall', '-9', app_id], stdout=devnull, stderr=devnull)
        except Exception:
            pass
    devnull.close()

    time.sleep(0.4)

    # Always drop OS caches to reclaim inactive pagecache
    try:
        with open('/proc/sys/vm/drop_caches', 'w') as f:
            f.write('3\n')
    except Exception:
        try:
            subprocess.call(['sh', '-c', 'echo 3 > /proc/sys/vm/drop_caches'])
        except Exception:
            pass

    time.sleep(0.1)
    total_mb, avail_mb = get_meminfo()

    return {
        'status': 'ok',
        'closed': closed,
        'mem_total_mb': total_mb,
        'mem_available_mb': avail_mb
    }

if __name__ == '__main__':
    if ACTION == 'clean':
        targets = sys.argv[2].split(',') if len(sys.argv) > 2 else []
        res = clean_ram(targets)
        print(json.dumps(res))
    else:
        res = check_ram()
        print(json.dumps(res))
