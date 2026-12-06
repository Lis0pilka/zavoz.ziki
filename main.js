'use strict';
const {app,BrowserWindow,Tray,Menu,ipcMain,dialog}=require('electron');
const {spawn}=require('node:child_process');
const path=require('node:path'); const readline=require('node:readline');
const fs=require('node:fs');
const {CasinoStore}=require('./casino-store');
let casinoStore;
let win, tray, child, closing=false, seq=0, cfg=null, lastStatus='Запуск фонового модуля…', pending=new Map();
const asset=n=>path.join(__dirname,'renderer','assets',n);
// Opt-in fallback for graphics-driver problems, not the default.
if(process.argv.includes('--software-rendering')) app.disableHardwareAcceleration();
function send(event,value){if(win&&!win.isDestroyed())win.webContents.send('service-event',{event,value});}
function show(page='automation'){if(!win)return;win.show();if(win.isMinimized())win.restore();win.focus();if(page)send('navigate',page);}
function request(cmd,data){return new Promise((resolve,reject)=>{
 if(!child||!child.stdin.writable)return reject(new Error('Фоновый модуль не запущен.'));
 const id=++seq,timer=setTimeout(()=>{pending.delete(id);reject(new Error('Нет ответа фонового модуля.'));},15000);
 pending.set(id,{resolve,reject,timer});child.stdin.write(JSON.stringify({id,cmd,data})+'\n',err=>{if(err){clearTimeout(timer);pending.delete(id);reject(err);}});
});}
function startService(){
 const executable=app.isPackaged?path.join(process.resourcesPath,'service','ClubAdminService.exe'):path.join(__dirname,'backend','dist','ClubAdminService','ClubAdminService.exe');
 const bundled=app.isPackaged?path.join(process.resourcesPath,'tesseract','tesseract.exe'):path.join(__dirname,'vendor','tesseract','tesseract.exe');
 const env={...process.env};
 delete env.CLUBADMIN_BUNDLED_TESSERACT;
 if(fs.existsSync(bundled))env.CLUBADMIN_BUNDLED_TESSERACT=bundled;
 child=spawn(executable,[],{windowsHide:true,stdio:['pipe','pipe','pipe'],env});
 const failed=()=>{lastStatus='Фоновый модуль остановлен. Перезапустите ClubAdmin.';send('status',lastStatus);for(const p of pending.values()){clearTimeout(p.timer);p.reject(new Error(lastStatus));}pending.clear();};
 child.on('error',failed);child.on('exit',failed);child.stderr.resume();child.stdin.on('error',()=>{});
 readline.createInterface({input:child.stdout}).on('line',line=>{let m;try{m=JSON.parse(line);}catch{return;}
  if(m.id){const p=pending.get(m.id);if(!p)return;pending.delete(m.id);clearTimeout(p.timer);m.error?p.reject(new Error(m.error)):p.resolve(m.value);return;}
  if(m.event==='ready')cfg=m.value;
  if(['status','done','hotkey'].includes(m.event))lastStatus=m.value;
  if(m.event==='bindingDone')show();
  send(m.event,m.value);
 });
}
if(!app.requestSingleInstanceLock()){app.quit();}else{
 app.on('second-instance',()=>show());
 app.whenReady().then(()=>{
  casinoStore=new CasinoStore(path.join(app.getPath('appData'),'ClubAdmin','casino-v1.json'));
  win=new BrowserWindow({width:1320,height:910,minWidth:1000,minHeight:660,frame:false,roundedCorners:true,transparent:false,backgroundColor:'#15152b',show:false,icon:asset('ClubAdmin.ico'),webPreferences:{preload:path.join(__dirname,'preload.js'),contextIsolation:true,nodeIntegration:false,sandbox:true}});
  win.webContents.setWindowOpenHandler(()=>({action:'deny'}));win.webContents.on('will-navigate',e=>e.preventDefault());
  win.webContents.session.setPermissionRequestHandler((_w,_p,cb)=>cb(false));
  startService();
  win.loadFile(path.join(__dirname,'renderer','index.html'));win.once('ready-to-show',()=>win.show());
  win.on('close',e=>{if(!closing){e.preventDefault();win.hide();}});
  tray=new Tray(asset('ClubAdmin.ico'));tray.setToolTip('ClubAdmin 1.7');tray.setContextMenu(Menu.buildFromTemplate([{label:'Настройки',click:()=>show('automation')},{type:'separator'},{label:'Выход',click:()=>app.quit()}]));tray.on('double-click',()=>show());
 });
 app.on('before-quit',()=>{closing=true;if(child){child.stdin.end();child.kill();}});
}
ipcMain.handle('get-state',()=>({cfg,status:lastStatus}));
ipcMain.handle('service',async(_e,cmd,data)=>{if(!['save','clear','test','bind','get'].includes(cmd))throw new Error('Команда запрещена.');const result=await request(cmd,data);if(['save','clear','get'].includes(cmd))cfg=result;if(['test','bind'].includes(cmd)&&result)win.hide();return result;});
ipcMain.handle('pick-exe',async(_e,type)=>{const r=await dialog.showOpenDialog(win,{title:type==='tess'?'Выберите tesseract.exe':'Выберите EXE программы подключения',properties:['openFile'],filters:[{name:'Программа Windows',extensions:['exe']}]});return r.canceled?'':r.filePaths[0];});
ipcMain.handle('window-action',(_e,action)=>{if(action==='hide')win.hide();if(action==='min')win.minimize();if(action==='max')win.isMaximized()?win.unmaximize():win.maximize();if(action==='quit')app.quit();});

ipcMain.on('casino-state',(e,action,n)=>{try{if(!casinoStore||e.sender!==win.webContents)throw Error('Недоступно.');e.returnValue={ok:true,state:casinoStore.action(action,n)};}catch(err){e.returnValue={ok:false,error:err.message};}});
