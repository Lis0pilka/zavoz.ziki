'use strict';
// All amounts are non-redeemable virtual points. The bet covers the entire grid.
(function(root){
  const themes={
    'Classic 777 • 3×5':{rows:3,cols:5,symbols:['7','BAR','★','♦','♣'],theme:'classic'},
    'Fruit Party • 4×5':{rows:4,cols:5,symbols:['🍒','🍋','🍇','🍉','🍊','🍓'],theme:'fruit'},
    'Neon Five • 5×6':{rows:5,cols:6,symbols:['⚡','💎','👑','★','☾','♠'],theme:'neon'},
    'Galaxy • 6×6':{rows:6,cols:6,symbols:['🪐','☄','🌙','🌟','🚀','💎'],theme:'galaxy'}
  };
  function linesFor(rows,cols){
    const result=[];
    for(let r=0;r<rows;r++) result.push(Array(cols).fill(r));
    for(let r=0;r<rows-1;r++){
      result.push(Array.from({length:cols},(_,c)=>r+c%2));
      result.push(Array.from({length:cols},(_,c)=>r+1-c%2));
    }
    return result;
  }
  function spin(t,rng=Math.random){return Array.from({length:t.rows},()=>Array.from({length:t.cols},()=>t.symbols[Math.floor(rng()*t.symbols.length)]));}
  function evaluate(grid){
    const rows=grid.length,cols=grid[0].length,lines=linesFor(rows,cols),wins=[],cells=new Set();let sum=0;
    const pay={3:3,4:10,5:25,6:36};
    lines.forEach((line,i)=>{const symbol=grid[line[0]][0];let count=1;while(count<cols&&grid[line[count]][count]===symbol)count++;const multiplier=pay[count]||0;if(multiplier){sum+=multiplier;wins.push({line:i+1,symbol,count,multiplier});for(let c=0;c<count;c++)cells.add(line[c]*cols+c);}});
    return {multiplier:sum/lines.length,wins,cells:[...cells],lines:lines.length};
  }
  const lib={themes,linesFor,spin,evaluate};
  if(typeof module!=='undefined'&&module.exports)module.exports=lib;else root.ClubSlots=lib;
})(typeof window==='undefined'?globalThis:window);
