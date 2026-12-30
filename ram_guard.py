#!/usr/bin/env python
# -*- coding: utf-8 -*-
import sys
import os
import json
import base64
import subprocess
import time

PROTECTED_APPS = {
    'com.webos.app.home',
    'com.webos.app.fullhome',
    'com.webos.app.livetv',
    'com.webos.app.inputcommon',
    'com.webos.app.screensaver',
    'com.webos.app.settings',
    'com.palm.app.settings',
    'com.webos.app.voice',
    'com.webos.app.notificationcenter',
    'com.webos.app.softwareupdate',
    'com.webos.app.systemui',
    'org.webosbrew.hbchannel',
    'io.github.pajretx.doomlauncher',
    'com.doom.launcher',
    'none'
}

APP_NAMES = {
    'youtube.leanback.v4': 'YouTube',
    'netflix': 'Netflix',
    'amazon': 'Prime Video',
    'com.webos.app.browser': 'Web Browser',
    'airplay': 'Apple AirPlay',
}

def _is_protected(app_id):
    if not app_id or app_id in PROTECTED_APPS:
        return True
    if app_id.startswith('com.webos.app.hdmi') or app_id.startswith('com.webos.service'):
        return True
    if app_id.startswith('com.webos.app.tv') or app_id.startswith('com.webos.app.home'):
        return True
    return False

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
        if _is_protected(app_id):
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

    total_mb, avail_mb = get_meminfo()
    return {
        'status': 'ok',
        'mem_total_mb': total_mb,
        'mem_available_mb': avail_mb,
        'apps': apps
    }

def clean_ram(target_ids):
    closed = []
    if not target_ids:
        total_mb, avail_mb = get_meminfo()
        return {'status': 'ok', 'closed': [], 'mem_total_mb': total_mb, 'mem_available_mb': avail_mb}

    devnull = open(os.devnull, 'wb')
    try:
        for app_id in target_ids:
            app_id = str(app_id).strip()
            if _is_protected(app_id):
                continue
            # Polite close via webOS Application Manager only (no killall -9, no drop_caches)
            try:
                subprocess.call(
                    ['luna-send', '-n', '1', 'luna://com.webos.applicationManager/closeByAppId', json.dumps({'id': app_id})],
                    stdout=devnull, stderr=devnull
                )
                closed.append(app_id)
            except Exception:
                pass
    finally:
        devnull.close()

    time.sleep(1.0)
    total_mb, avail_mb = get_meminfo()
    return {
        'status': 'ok',
        'closed': closed,
        'mem_total_mb': total_mb,
        'mem_available_mb': avail_mb
    }

if __name__ == '__main__':
    action = sys.argv[1] if len(sys.argv) > 1 else "check"
    if action == '--json-b64' and len(sys.argv) > 2:
        try:
            payload = json.loads(base64.b64decode(sys.argv[2]).decode('utf-8'))
        except Exception as e:
            print(json.dumps({'status': 'error', 'error': str(e)}))
            sys.exit(1)
        act = payload.get('action', 'check')
        if act == 'clean':
            targets = payload.get('targets', [])
            if isinstance(targets, str):
                targets = [t.strip() for t in targets.split(',') if t.strip()]
            print(json.dumps(clean_ram(targets)))
        else:
            print(json.dumps(check_ram()))
    elif action == 'clean':
        targets = sys.argv[2].split(',') if len(sys.argv) > 2 else []
        print(json.dumps(clean_ram(targets)))
    else:
        print(json.dumps(check_ram()))
