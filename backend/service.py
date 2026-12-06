"""Local Windows utility; requires authorized administration access."""
import base64, ctypes, ctypes.wintypes as wt, csv, io, json, os, queue, re, shutil, subprocess, sys, threading, time
from pathlib import Path
import random

import psutil
import win32crypt
import win32gui
import win32process
from PIL import Image, ImageGrab, ImageDraw, ImageOps
import pyautogui as pag

APP = 'ClubAdmin'
STORE = Path(os.environ['LOCALAPPDATA']) / APP / 'settings.json'
HOTKEYS = {'Page Up': (0, 0x21), 'Ctrl + Page Up': (2, 0x21), 'F8': (0, 0x77), 'F9': (0, 0x78), 'F10': (0, 0x79)}
DEFAULT = dict(login='', secret='', client='', hotkey='Page Up', timeout=20, tesseract='', submit=False)
USER32 = ctypes.windll.user32
try:
    USER32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except Exception:
    try: USER32.SetProcessDPIAware()
    except Exception: pass
pag.PAUSE = 0.1

# Settings encrypted for the currently logged-in Windows user, not shared across clubs.
def load():
    if not STORE.exists(): return DEFAULT.copy()
    return DEFAULT | json.loads(STORE.read_text(encoding='utf-8'))

def save(data):
    STORE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STORE.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(tmp, STORE)

def encrypt(value):
    return base64.b64encode(win32crypt.CryptProtectData(value.encode('utf-8'), APP, None, None, None, 1)).decode('ascii')

def decrypt(value):
    return win32crypt.CryptUnprotectData(base64.b64decode(value), None, None, None, 1)[1].decode('utf-8')

def exe_path(hwnd):
    _, pid = win32process.GetWindowThreadProcessId(hwnd)
    return os.path.normcase(psutil.Process(pid).exe())

def foreground():
    h = win32gui.GetForegroundWindow()
    if not h: raise RuntimeError('Нет активного окна.')
    return h, exe_path(h)

def find_tesseract(config):
    candidates = [config.get('tesseract'), os.environ.get('CLUBADMIN_BUNDLED_TESSERACT'), shutil.which('tesseract'),
                  str(Path(os.environ.get('ProgramFiles', r'C:\Program Files')) / 'Tesseract-OCR' / 'tesseract.exe')]
    for p in candidates:
        if p and Path(p).is_file(): return p
    raise RuntimeError('Установите Tesseract OCR с языками English и Russian или укажите путь к tesseract.exe.')

def ocr(image, exe, enhanced=False, scale=1, psm=11, offset=(0,0), timeout=12, lang="eng+rus"):
    # Screenshot is streamed directly, never saved to a file or uploaded.
    buffer = io.BytesIO()
    gray = ImageOps.grayscale(image)
    if enhanced:
        gray = ImageOps.autocontrast(gray, cutoff=1)
    if scale != 1:
        gray = gray.resize((gray.width * scale, gray.height * scale), Image.Resampling.LANCZOS)
    gray.save(buffer, format='PNG', compress_level=1)
    args = [exe, 'stdin', 'stdout', '-l', lang, '--psm', str(psm)]
    data = Path(exe).parent / 'tessdata'
    if all((data / (lang + '.traineddata')).is_file() for lang in ('eng','rus')):
        args += ['--tessdata-dir', str(data)]
    args += ['tsv']
    try:
        result = subprocess.run(args, input=buffer.getvalue(), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=timeout, creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    except subprocess.TimeoutExpired:
        raise TimeoutError('Превышено время OCR.') from None
    if result.returncode:
        detail = result.stderr.decode('utf-8', errors='replace').strip()[:900]
        raise RuntimeError('Ошибка Tesseract: ' + (detail or str(result.returncode)))
    lines = {}
    for row in csv.DictReader(io.StringIO(result.stdout.decode('utf-8', errors='replace')), delimiter='\t'):
        if row.get('level') != '5' or not row.get('text','').strip(): continue
        key = tuple(row[k] for k in ('block_num','par_num','line_num'))
        lines.setdefault(key, []).append(row)
    out = []
    for words in lines.values():
        text = ' '.join(w['text'] for w in words).casefold()
        left = min(int(w['left']) for w in words); top = min(int(w['top']) for w in words)
        right = max(int(w['left']) + int(w['width']) for w in words)
        bottom = max(int(w['top']) + int(w['height']) for w in words)
        out.append((text,left//scale+offset[0],top//scale+offset[1],right//scale+offset[0],bottom//scale+offset[1]))
    return out


def scan_regions(image):
    w,h=image.size
    a,b,c,d=int(w*.23),int(h*.18),int(w*.77),int(h*.82)
    center=image.crop((a,b,c,d))
    yield 'Центр ×3, ENG+RUS',center,(a,b),3,11,'eng+rus'
    yield 'Центр ×3, ENG',center,(a,b),3,11,'eng'
    yield 'Центр ×3, RUS',center,(a,b),3,11,'rus'
    yield 'Всё окно, ENG+RUS',image,(0,0),1,11,'eng+rus'
    yield 'Центр ×2, ENG+RUS (PSM 6)',center,(a,b),2,6,'eng+rus'
    yield 'Всё окно ×2, ENG',image,(0,0),2,11,'eng'
    yield 'Всё окно ×2, RUS',image,(0,0),2,11,'rus'


def normalized(text):
    return ' '.join(re.findall(r'[a-zа-яё0-9]+',text.casefold()))


def one_edit(a,b):
    # Only a single substitution, insertion or deletion is tolerated.
    if a==b: return True
    if abs(len(a)-len(b))>1: return False
    if len(a)==len(b): return sum(x!=y for x,y in zip(a,b))==1
    if len(a)>len(b): a,b=b,a
    return any(b[:i]+b[i+1:]==a for i in range(len(b)))


def is_header(text):
    words=normalized(text).split()
    target=['sysinternals','run','as','different','user']
    # Require the full phrase; allow one minor error only in a long word.
    for i in range(len(words)-4):
        part=words[i:i+5]
        if part[1:3]!=target[1:3] or part[4]!=target[4]: continue
        if part==target: return True
        if part[0]==target[0] and one_edit(part[3],target[3]): return True
        if part[3]==target[3] and one_edit(part[0],target[0]): return True
    return False


def labels(lines):
    headers=[l for l in lines if is_header(l[0])]
    purposes=[l for l in lines if 'credentials' in normalized(l[0]).split() and 'taskmgr' in normalized(l[0]).split()]
    users=[l for l in lines if any(q in normalized(l[0]) for q in ('имя пользователя','user name','username'))]
    passwords=[l for l in lines if normalized(l[0]) in ('пароль','password')]
    return headers,purposes,users,passwords


def locate(lines):
    headers,purposes,users,passwords=labels(lines)
    matches=[]
    for header in headers:
        for purpose in purposes:
            for user in users:
                for pwd in passwords:
                    if not (header[2]<purpose[2]<user[2]<pwd[2]): continue
                    if max(abs(header[1]-purpose[1]),abs(user[1]-header[1]),abs(pwd[1]-user[1]))>max(45,(header[4]-header[2])*3): continue
                    gap=pwd[2]-user[4]
                    if not 8<gap<250: continue
                    # Limit matches to a compact dialog, not unrelated distant labels.
                    if pwd[2]-header[2]>max(220, (header[4]-header[2])*22): continue
                    matches.append((user[1]+max(10,user[4]-user[2]),user[4]+int(gap*.52)))
    if not matches: return None
    # Multiple OCR readings of the same field are expected; distinct fields are not.
    if max(x for x,y in matches)-min(x for x,y in matches)>12 or max(y for x,y in matches)-min(y for x,y in matches)>12: return None
    return (round(sum(x for x,y in matches)/len(matches)),round(sum(y for x,y in matches)/len(matches)))

# Native Unicode input (no clipboard, no plaintext saved to logs).
ULONG_PTR = ctypes.c_size_t
class KEYBDINPUT(ctypes.Structure):
    _fields_ = [('wVk',wt.WORD),('wScan',wt.WORD),('dwFlags',wt.DWORD),('time',wt.DWORD),('dwExtraInfo',ULONG_PTR)]
class MOUSEINPUT(ctypes.Structure):
    _fields_ = [('dx',wt.LONG),('dy',wt.LONG),('mouseData',wt.DWORD),('dwFlags',wt.DWORD),('time',wt.DWORD),('dwExtraInfo',ULONG_PTR)]
class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [('uMsg',wt.DWORD),('wParamL',wt.WORD),('wParamH',wt.WORD)]
class INPUTUNION(ctypes.Union):
    _fields_ = [('ki',KEYBDINPUT),('mi',MOUSEINPUT),('hi',HARDWAREINPUT)]
class INPUT(ctypes.Structure):
    _fields_ = [('type',wt.DWORD),('u',INPUTUNION)]
USER32.SendInput.argtypes = [wt.UINT,ctypes.POINTER(INPUT),ctypes.c_int]
USER32.SendInput.restype = wt.UINT

def send_text(text, check):
    data = text.encode('utf-16-le')
    for i in range(0,len(data),2):
        check()
        unit = int.from_bytes(data[i:i+2], 'little')
        pair = (INPUT*2)(INPUT(1, INPUTUNION(ki=KEYBDINPUT(0,unit,4,0,0))),
                         INPUT(1, INPUTUNION(ki=KEYBDINPUT(0,unit,6,0,0))))
        if USER32.SendInput(2,pair,ctypes.sizeof(INPUT)) != 2:
            raise RuntimeError('Windows заблокировала программный ввод.')
        time.sleep(0.025)

class Service:
    def __init__(self):
        self.events=queue.Queue(); self.commands=queue.Queue(); self.stop=threading.Event()
        self.busy=False; self.binding=False
        try: self.cfg=load()
        except Exception: self.cfg=DEFAULT.copy(); self.events.put(('status','Не удалось прочитать настройки.'))
    def public(self):
        return {k:v for k,v in self.cfg.items() if k in DEFAULT and k!='secret'} | {'hasSecret':bool(self.cfg.get('secret'))}
    def start(self,test):
        if self.busy or self.binding or self.stop.is_set(): return False
        c=self.cfg.copy()
        if not c['client'] or (not test and (not c['login'] or not c['secret'])):
            self.events.put(('status','Сначала укажите программу, логин и пароль и сохраните.')); return False
        self.busy=True
        if test: self.events.put(('status','Переключитесь в окно подключения за 4 секунды.'))
        threading.Thread(target=self.worker,args=(c,test),daemon=True).start()
        return True
    def command(self,msg):
        cmd=msg['cmd']; data=msg.get('data') or {}
        if cmd=='get': return self.public()
        if cmd=='test': return self.start(True)
        if cmd=='quit': self.stop.set(); return True
        if self.busy: raise RuntimeError('Дождитесь окончания операции.')
        if cmd=='save':
            c=self.cfg.copy()
            for k in ('login','client','tesseract'):
                c[k]=str(data.get(k,''))
            c['timeout']=int(data['timeout']); c['hotkey']=data['hotkey']; c['submit']=bool(data.get('submit'))
            if not 5<=c['timeout']<=90 or c['hotkey'] not in HOTKEYS: raise RuntimeError('Проверьте горячую клавишу и ожидание (5–90 сек.).')
            if data.get('password'): c['secret']=encrypt(data['password'])
            save(c); self.cfg=c; return self.public()
        if cmd=='clear':
            c=self.cfg | {'secret':''}; save(c); self.cfg=c; return self.public()
        if cmd=='bind':
            # Frontend hides its window and gives the operator time to choose the client.
            self.binding=True
            def capture():
                try:
                    time.sleep(5); h,p=foreground(); self.events.put(('bound',p))
                except Exception: self.events.put(('status','Не удалось определить окно.'))
                finally: self.binding=False; self.events.put(('bindingDone',True))
            threading.Thread(target=capture,daemon=True).start(); return True
        raise RuntimeError('Неизвестная команда.')
    def hotkeys(self):
        active=None; registered=False; msg=wt.MSG()
        # Dedicated native message queue keeps hotkey alive between operations.
        try:
            while not self.stop.is_set():
                desired=self.cfg.get('hotkey','Page Up')
                if desired != active:
                    if registered: USER32.UnregisterHotKey(None,1)
                    mod,vk=HOTKEYS.get(desired,HOTKEYS['Page Up']); registered=bool(USER32.RegisterHotKey(None,1,mod|0x4000,vk)); active=desired
                    self.events.put(('hotkey',f'Горячая клавиша: {desired}' if registered else 'Клавиша занята. Выберите другую и сохраните.'))
                while USER32.PeekMessageW(ctypes.byref(msg),None,0x0312,0x0312,1):
                    if registered and msg.wParam==1: self.events.put(('trigger',None))
                self.stop.wait(.04)
        finally:
            if registered: USER32.UnregisterHotKey(None,1)

    def worker(self,c,test):
        status='Операция завершена.'
        try:
            exe=find_tesseract(c)
            if test: time.sleep(4)
            hwnd,path=foreground()
            if path!=os.path.normcase(c['client']): raise RuntimeError('Активное окно не соответствует привязанной программе.')
            def check():
                if self.stop.is_set() or win32gui.GetForegroundWindow()!=hwnd:
                    raise RuntimeError('Активное окно изменилось после переключения или во время OCR. Ввод отменён; проверьте, не открывает ли клиент отдельное окно.')
                if pag.position().x==0 and pag.position().y==0: raise RuntimeError('Ввод остановлен перемещением курсора в верхний левый угол.')
            if not test:
                check(); pag.hotkey('ctrl','shift','tab'); time.sleep(.45)
            self.events.put(('status','Поиск окна Sysinternals для taskmgr…'))
            deadline=time.monotonic()+c['timeout']; match=None; best_count=-1; report='Нет захвата.'; history=[]
            while time.monotonic()<deadline and not match:
                check(); bbox=win32gui.GetWindowRect(hwnd)
                if bbox[2]<=bbox[0] or bbox[3]<=bbox[1]: raise RuntimeError('Окно подключения свёрнуто.')
                shot=ImageGrab.grab(bbox=bbox,all_screens=True)
                if test: self.events.put(('preview',shot.copy()))
                frame_lines=[]
                for name,region,offset,scale,psm,lang in scan_regions(shot):
                    remaining=deadline-time.monotonic()
                    if remaining<=0: break
                    check(); self.events.put(('status','OCR: '+name))
                    try:
                        lines=ocr(region,exe,enhanced=True,scale=scale,psm=psm,offset=offset,timeout=min(12,max(.1,remaining)),lang=lang)
                    except TimeoutError:
                        if test: history.append(name+': превышено время OCR.')
                        continue
                    check()
                    frame_lines.extend(line for line in lines if line not in frame_lines)
                    flags=[bool(group) for group in labels(frame_lines)]
                    summary=f'{name}; захват {shot.width}×{shot.height}; строк в проходе: {len(lines)}; суммарно по одному кадру: ' + ', '.join(f'{label}: {"да" if flag else "нет"}' for label,flag in zip(('Sysinternals','taskmgr','Логин','Пароль'),flags))
                    if test:
                        history.append(summary+'\n'+'\n'.join(line[0] for line in lines))
                        self.events.put(('details','\n\n'.join(history[-10:])))
                    if sum(flags)>best_count:
                        best_count=sum(flags); report=summary
                    point=locate(frame_lines)
                    if point:
                        match=(bbox[0]+point[0],bbox[1]+point[1]); report=summary; break
                if not match: time.sleep(.25)
            if not match: raise RuntimeError('Окно не найдено. ' + report + ('; проверьте взаимное расположение полей.' if best_count==4 else '.'))
            if test: status='OCR: окно найдено. Данные не вводились. ' + report; return
            # Recheck foreground before each step. No retry of credentials.
            secret=decrypt(c['secret']); check(); pag.click(*match); time.sleep(.15); check(); pag.hotkey('ctrl','a'); send_text(c['login'],check)
            check(); pag.press('tab'); time.sleep(.15); check(); pag.hotkey('ctrl','a'); send_text(secret,check); del secret
            if c['submit']: check(); pag.press('enter'); status='Данные введены, Enter нажат. Проверьте результат на удалённом ПК.'
            else: status='Данные введены. Проверьте окно и подтвердите вход вручную.'
        except Exception as e:
            status=str(e) if isinstance(e,RuntimeError) else f'Ошибка операции ({type(e).__name__}). Проверьте подключение, OCR и доступность ввода.'
            if test and isinstance(e,RuntimeError): self.events.put(('details', ('\n\n'.join(history[-10:])+'\n\n' if 'history' in locals() else '')+status))
        finally: self.events.put(('done',status))


def emit(obj):
    print(json.dumps(obj,ensure_ascii=True),flush=True)

def run():
    svc=Service()
    def receive():
        try:
            for line in sys.stdin:
                try: svc.commands.put(json.loads(line))
                except ValueError: pass
        finally: svc.stop.set()
    threading.Thread(target=receive,daemon=True).start()
    threading.Thread(target=svc.hotkeys,daemon=True).start()
    emit({'event':'ready','value':svc.public()})
    while not svc.stop.is_set():
        try:
            while True:
                msg=svc.commands.get_nowait()
                try: emit({'id':msg['id'],'value':svc.command(msg)})
                except Exception as e: emit({'id':msg.get('id'),'error':str(e) if isinstance(e,RuntimeError) else 'Не удалось выполнить команду.'})
        except queue.Empty: pass
        try:
            while True:
                event,value=svc.events.get_nowait()
                if event=='trigger': svc.start(False); continue
                if event=='done': svc.busy=False
                if event=='preview':
                    buf=io.BytesIO(); value.thumbnail((1600,1000)); value.save(buf,format='PNG'); value='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode('ascii')
                emit({'event':event,'value':value})
        except queue.Empty: pass
        svc.stop.wait(.04)
if __name__=='__main__': run()
