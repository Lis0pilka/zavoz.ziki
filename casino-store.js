'use strict';
const fs=require('node:fs');
const path=require('node:path');
const INITIAL=1000, MAX=1_000_000_000_000;
function valid(s){return s&&s.version===1&&Number.isSafeInteger(s.balance)&&s.balance>=0&&s.balance<=MAX&&Number.isSafeInteger(s.pending)&&s.pending>=0&&s.pending+s.balance<=MAX;}
class CasinoStore{
 constructor(file){this.file=file;this.state=null;}
 write(s){if(!valid(s))throw Error('Некорректный баланс.');fs.mkdirSync(path.dirname(this.file),{recursive:true});const tmp=this.file+'.tmp';let fd;try{fd=fs.openSync(tmp,'w',0o600);fs.writeFileSync(fd,JSON.stringify(s)+'\n');fs.fsyncSync(fd);fs.closeSync(fd);fd=undefined;fs.renameSync(tmp,this.file);}finally{if(fd!==undefined)fs.closeSync(fd);try{fs.unlinkSync(tmp);}catch(e){if(e.code!=='ENOENT')throw e;}}this.state=s;return {...s};}
 load(){if(this.state)return {...this.state};let s;try{s=JSON.parse(fs.readFileSync(this.file,'utf8'));}catch(e){if(e.code==='ENOENT')return this.write({version:1,balance:INITIAL,pending:0});throw Error('Не удалось прочитать файл баланса. Он не был перезаписан.');}if(!valid(s))throw Error('Файл баланса повреждён. Он не был перезаписан.');if(s.pending)return this.write({version:1,balance:s.balance+s.pending,pending:0});this.state=s;return {...s};}
 action(action,n){const s=this.load();if(action==='get')return s;if(action==='start'){if(s.pending||!Number.isSafeInteger(n)||n<=0||n>s.balance)throw Error('Недопустимая ставка.');return this.write({...s,balance:s.balance-n,pending:n});}if(action==='settle'){if(!s.pending||!Number.isSafeInteger(n)||n<0||n>s.pending*36)throw Error('Недопустимый расчёт.');return this.write({...s,balance:Math.min(MAX,s.balance+n),pending:0});}if(action==='reset'){if(s.pending)throw Error('Сначала завершите раунд.');return this.write({version:1,balance:INITIAL,pending:0});}throw Error('Неизвестная операция.');}
}
module.exports={CasinoStore};
