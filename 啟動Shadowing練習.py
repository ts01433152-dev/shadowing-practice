#!/usr/bin/env python3
"""
Shadowing Practice 啟動器
雙擊執行，或在 Terminal 輸入：python3 啟動Shadowing練習.py
"""
import http.server
import socketserver
import webbrowser
import threading
import os
import sys
import time
import json
import re
import urllib.request
import urllib.parse

PORT = 8765
DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(DIR)

# Auto-install youtube-transcript-api if not present
try:
    from youtube_transcript_api import YouTubeTranscriptApi
    YTA_AVAILABLE = True
except ImportError:
    print("正在安裝 youtube-transcript-api（只需一次）...")
    import subprocess
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install", "youtube-transcript-api", "--quiet"],
        capture_output=True, text=True
    )
    if result.returncode == 0:
        from youtube_transcript_api import YouTubeTranscriptApi
        YTA_AVAILABLE = True
        print("安裝完成 ✓")
    else:
        YTA_AVAILABLE = False
        print(f"安裝失敗，改用內建方式: {result.stderr.strip()}")

FILE = "shadowing_practice.html"
if not os.path.exists(FILE):
    FILE = "index.html"

if not os.path.exists(FILE):
    print("找不到 shadowing_practice.html 或 index.html")
    print("請確認此腳本與網頁檔案在同一個資料夾。")
    input("按 Enter 關閉...")
    sys.exit(1)

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept-Language': 'en-US,en;q=0.9',
}

def fetch_via_yta(video_id, tlang=None):
    """Use youtube-transcript-api — supports both v0.5 (class methods) and v0.6+ (instance methods)."""

    def raw_to_events(raw):
        events = []
        for seg in raw:
            try:
                start = float(seg['start']); dur = float(seg.get('duration', 3)); text = str(seg['text'])
            except (TypeError, KeyError):
                start = float(getattr(seg, 'start', 0)); dur = float(getattr(seg, 'duration', 3)); text = str(getattr(seg, 'text', ''))
            if text.strip():
                events.append({'tStartMs': int(start*1000), 'dDurationMs': int(dur*1000), 'segs': [{'utf8': text}]})
        return events

    # ── v0.6+ instance API ──────────────────────────────────────
    try:
        api = YouTubeTranscriptApi()  # v0.6+ uses instance

        # Try fetch directly with language preference
        for langs in (['en', 'en-US', 'en-GB'], None):
            try:
                if tlang:
                    continue
                raw = api.fetch(video_id, languages=langs) if langs else api.fetch(video_id)
                events = raw_to_events(raw)
                if events:
                    return {'source': 'yta', 'lang': 'en', 'langName': 'English', 'events': events, 'tracks': []}
            except Exception:
                pass

        # Try listing (v0.6+)
        try:
            tl = api.list(video_id)
            all_tracks = list(tl)
            # Pick best track
            pick = None
            for t in all_tracks:
                if t.language_code.startswith('en') and not getattr(t, 'is_generated', True):
                    pick = t; break
            if not pick:
                for t in all_tracks:
                    if t.language_code.startswith('en'):
                        pick = t; break
            if not pick and all_tracks:
                pick = all_tracks[0]
            if pick:
                raw = pick.translate(tlang).fetch() if tlang else pick.fetch()
                events = raw_to_events(raw)
                tracks = [{'lang': t.language_code, 'name': t.language, 'url': ''} for t in all_tracks]
                if events:
                    return {'source': 'yta', 'lang': pick.language_code, 'langName': pick.language, 'events': events, 'tracks': tracks}
        except Exception as e:
            print(f"[YTA v0.6 list error] {e}")

    except TypeError:
        pass  # v0.5 doesn't support instantiation — fall through

    # ── v0.5 class-method API ────────────────────────────────────
    try:
        if not tlang:
            raw = YouTubeTranscriptApi.get_transcript(video_id, languages=['en', 'en-US', 'en-GB'])
            events = raw_to_events(raw)
            if events:
                return {'source': 'yta', 'lang': 'en', 'langName': 'English', 'events': events, 'tracks': []}
    except Exception:
        pass
    try:
        if not tlang:
            raw = YouTubeTranscriptApi.get_transcript(video_id)
            events = raw_to_events(raw)
            if events:
                return {'source': 'yta', 'events': events, 'tracks': []}
    except Exception as e:
        print(f"[YTA v0.5 error] {e}")

    return None


def fetch_transcript(video_id, tlang=None):
    """Fetch YouTube transcript. Returns dict with 'events' list or 'error' string."""

    # Step 0: Raw timedtext API — gives word-level segs.tOffsetMs for karaoke highlighting
    for lang, kind in [('en',''),('en-US',''),('en-GB',''),('a.en',''),('en','asr'),('en-US','asr')]:
        try:
            url = f'https://www.youtube.com/api/timedtext?v={video_id}&lang={lang}&fmt=json3'
            if kind: url += f'&kind={kind}'
            if tlang: url += f'&tlang={tlang}'
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=8) as r:
                content = r.read()
            if not content.strip(): continue
            data = json.loads(content.decode('utf-8'))
            events = [e for e in data.get('events', []) if e.get('segs')]
            if events:
                print(f'[timedtext] ✓ lang={lang} events={len(events)}')
                return {'source': 'timedtext', 'lang': lang, 'langName': 'English', 'events': events}
        except Exception:
            continue

    # Step 1: youtube-transcript-api (segment-level only, no word timing)
    if YTA_AVAILABLE:
        result = fetch_via_yta(video_id, tlang=tlang)
        if result:
            return result

    # Step 2: Fetch YouTube watch page
    try:
        req = urllib.request.Request(
            f'https://www.youtube.com/watch?v={video_id}',
            headers=HEADERS
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            html = resp.read().decode('utf-8', errors='replace')
    except Exception as e:
        return {'error': f'Could not reach YouTube: {e}'}

    # Step 2: Try multiple patterns to extract ytInitialPlayerResponse
    player_data = None
    patterns = [
        r'ytInitialPlayerResponse\s*=\s*(\{.+?\})\s*;?\s*(?:var\s+\w|</script>|if\s*\()',
        r'ytInitialPlayerResponse\s*=\s*(\{.+?\})\s*;',
        r'"playerCaptionsTracklistRenderer":.+?"captionTracks":\[(.+?)\]',
    ]
    for pat in patterns[:2]:
        m = re.search(pat, html, re.DOTALL)
        if m:
            try:
                player_data = json.loads(m.group(1))
                break
            except Exception:
                # Try to fix truncated JSON by finding the matching brace
                try:
                    txt = m.group(1)
                    depth = 0
                    for i, ch in enumerate(txt):
                        if ch == '{': depth += 1
                        elif ch == '}':
                            depth -= 1
                            if depth == 0:
                                player_data = json.loads(txt[:i+1])
                                break
                    if player_data:
                        break
                except Exception:
                    pass

    tracks = []
    if player_data:
        try:
            caption_data = player_data.get('captions', {})
            renderer = caption_data.get('playerCaptionsTracklistRenderer', {})
            tracks = renderer.get('captionTracks', [])
        except Exception:
            pass

    # Also try scraping baseUrl directly from raw HTML if tracks still empty
    if not tracks:
        raw_tracks = re.findall(r'"baseUrl"\s*:\s*"(https://www\.youtube\.com/api/timedtext[^"]+)"', html)
        for url in raw_tracks:
            url = url.replace('\\u0026', '&')
            lang_m = re.search(r'[?&]lang=([^&]+)', url)
            lang = lang_m.group(1) if lang_m else '??'
            tracks.append({'baseUrl': url, 'languageCode': lang, 'name': {'simpleText': lang}})

    # Step 3: Sort tracks - prefer English, but try all
    def priority(t):
        lang = t.get('languageCode', '')
        name = t.get('name', {}).get('simpleText', '').lower()
        if lang == 'en' and 'auto' not in name: return 0
        if lang.startswith('en') and 'auto' not in name: return 1
        if lang == 'en': return 2
        if lang.startswith('en'): return 3
        return 99

    if tracks:
        tracks.sort(key=priority)
        lang_list = [
            {'lang': t.get('languageCode',''), 'name': t.get('name',{}).get('simpleText',''), 'url': t.get('baseUrl','')}
            for t in tracks[:8]
        ]
        # Try each track until one yields events
        for track in tracks[:5]:
            base_url = track.get('baseUrl', '')
            if not base_url:
                continue
            try:
                sep = '&' if '?' in base_url else '?'
                track_url = base_url + sep + 'fmt=json3'
                if tlang: track_url += f'&tlang={tlang}'
                req2 = urllib.request.Request(track_url, headers=HEADERS)
                with urllib.request.urlopen(req2, timeout=10) as r:
                    data = json.loads(r.read().decode('utf-8'))
                events = data.get('events', [])
                if events:
                    lang_code = track.get('languageCode', '')
                    lang_name = track.get('name', {}).get('simpleText', '')
                    return {'source': 'captions', 'lang': lang_code, 'langName': lang_name,
                            'events': events, 'tracks': lang_list}
            except Exception:
                continue

    # Step 4: Fallback — timedtext API with multiple params
    combos = [
        ('en', ''), ('en-US', ''), ('en-GB', ''), ('a.en', ''),
        ('en', 'asr'), ('en-US', 'asr'),
    ]
    for lang, kind in combos:
        try:
            url = f'https://www.youtube.com/api/timedtext?v={video_id}&lang={lang}&fmt=json3'
            if kind:
                url += f'&kind={kind}'
            if tlang:
                url += f'&tlang={tlang}'
            req3 = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req3, timeout=8) as r:
                content = r.read()
                if not content.strip():
                    continue
                data = json.loads(content.decode('utf-8'))
            events = data.get('events', [])
            if events:
                return {'source': 'timedtext', 'lang': lang, 'langName': f'{lang} (auto)', 'events': events}
        except Exception:
            continue

    # Return debug info so user knows what happened
    n_tracks = len(tracks)
    if n_tracks > 0:
        langs = [t.get('languageCode','?') for t in tracks]
        return {'error': f'Found {n_tracks} caption track(s) ({", ".join(langs)}) but could not fetch them. Video may require login.'}
    return {'error': 'This video has no accessible captions. Use Manual input (paste from YouTube transcript panel).'}


def fetch_track_by_url(base_url):
    """Fetch a specific caption track by its base URL."""
    try:
        url = base_url + '&fmt=json3'
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode('utf-8'))
        return {'events': data.get('events', [])}
    except Exception as e:
        return {'error': str(e)}


def translate_chunk(chunk, target_lang):
    if not chunk:
        return []
    joined = "\n".join(chunk)
    try:
        url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=en&tl={target_lang}&dt=t"
        data = urllib.parse.urlencode({'q': joined}).encode('utf-8')
        req = urllib.request.Request(url, data=data, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=10) as r:
            res = json.loads(r.read().decode('utf-8'))
        translated_joined = ""
        if res and res[0]:
            parts = [part[0] for part in res[0] if part[0]]
            translated_joined = "".join(parts)
        translated_lines = translated_joined.split('\n')
        translated_lines = [line.strip() for line in translated_lines if line.strip()]
        if len(translated_lines) == len(chunk):
            return translated_lines
        print(f"[Translation warning] Mismatch chunk size: {len(translated_lines)} vs {len(chunk)}")
        if len(translated_lines) < len(chunk):
            translated_lines.extend([""] * (len(chunk) - len(translated_lines)))
        else:
            translated_lines = translated_lines[:len(chunk)]
        return translated_lines
    except Exception as e:
        print(f"Translation chunk error: {e}")
        return chunk


def translate_texts(texts, target_lang='zh-TW'):
    translated_texts = []
    if target_lang == 'zh-Hant':
        target_lang = 'zh-TW'
    elif target_lang == 'zh-Hans':
        target_lang = 'zh-CN'
    chunk = []
    chunk_len = 0
    for text in texts:
        text = text.replace('\n', ' ').strip()
        if not text:
            text = " "
        if chunk_len + len(text) > 1500 or len(chunk) >= 50:
            translated_texts.extend(translate_chunk(chunk, target_lang))
            chunk = []
            chunk_len = 0
        chunk.append(text)
        chunk_len += len(text) + 1
    if chunk:
        translated_texts.extend(translate_chunk(chunk, target_lang))
    return translated_texts


def fetch_transcript_with_translation(video_id, tlang=None):
    res = fetch_transcript(video_id, tlang=None)
    if not res or 'error' in res:
        return res
    if not tlang:
        return res
    events = res.get('events', [])
    if not events:
        return res
    texts = []
    for e in events:
        segs = e.get('segs', [])
        text = "".join([s.get('utf8', '') for s in segs])
        texts.append(text)
    translated = translate_texts(texts, tlang)
    for i, e in enumerate(events):
        if i < len(translated):
            e['segs'] = [{'utf8': translated[i]}]
    res['lang'] = tlang
    res['langName'] = 'Traditional Chinese' if 'Hant' in tlang else 'Simplified Chinese'
    return res


class ShadowingHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass  # Suppress logs

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)

        if parsed.path == '/transcript':
            params = urllib.parse.parse_qs(parsed.query)
            video_id = params.get('v', [''])[0]
            if not video_id:
                self.send_json({'error': 'Missing ?v=VIDEO_ID'}, 400)
                return
            tlang = params.get('tlang', [None])[0]
            result = fetch_transcript_with_translation(video_id, tlang=tlang)
            self.send_json(result)

        elif parsed.path == '/transcript/track':
            params = urllib.parse.parse_qs(parsed.query)
            base_url = urllib.parse.unquote(params.get('url', [''])[0])
            if not base_url:
                self.send_json({'error': 'Missing ?url=...'}, 400)
                return
            result = fetch_track_by_url(base_url)
            self.send_json(result)

        else:
            super().do_GET()

    def send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(body)


def start_server():
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("", PORT), ShadowingHandler) as httpd:
        httpd.serve_forever()

t = threading.Thread(target=start_server, daemon=True)
t.start()
time.sleep(0.8)

url = f"http://localhost:{PORT}/{FILE}"
print("=" * 50)
print("Shadowing Practice 已啟動")
print(f"網址：{url}")
print("逐字稿代理：http://localhost:{PORT}/transcript?v=VIDEO_ID")
print("=" * 50)
print("瀏覽器即將自動開啟...")
print("關閉此視窗即停止伺服器。")

webbrowser.open(url)

try:
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    print("\n伺服器已停止。")
