const {contextBridge,ipcRenderer}=require('electron');
contextBridge.exposeInMainWorld('club',{
 casino:(action,n)=>ipcRenderer.sendSync('casino-state',action,n),
 state:()=>ipcRenderer.invoke('get-state'),
 call:(cmd,data)=>ipcRenderer.invoke('service',cmd,data),
 pick:type=>ipcRenderer.invoke('pick-exe',type),
 window:action=>ipcRenderer.invoke('window-action',action),
 listen:callback=>ipcRenderer.on('service-event',(_e,m)=>callback(m))
});
