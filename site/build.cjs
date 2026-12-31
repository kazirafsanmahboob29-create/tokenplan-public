// Build a portable HTML file with no runtime requests, even under file://.
const fs = require('node:fs');
const {models} = require('./costs.js');
process.chdir(__dirname);
const read = file => fs.readFileSync(file,'utf8');

function font(name) {
  const data = fs.readFileSync('assets/'+name.toLowerCase()+'-latin-wght-normal.woff2');
  return '/* '+read('assets/'+name+'-OFL.txt')+' */\n'+
    '@font-face{font-family:'+name+';font-weight:200 800;font-display:swap;'+
    'src:url(data:font/woff2;base64,'+data.toString('base64')+') format("woff2")}';
}

// Each square is one percent of input. The same grid is used by the controls.
function blocks(value, square=false) {
  const cells = '<i></i>'.repeat(value)+'<i class="fresh"></i>'.repeat(100-value);
  return '<span aria-hidden="true" class="blocks'+(square?' square':'')+'">'+cells+'</span>';
}
function share(value) {
  return '<td><span class="share">'+blocks(value)+value+'%</span></td>';
}
function sample(label, count, rows) {
  return '<tbody><tr><th colspan="3" scope="rowgroup">'+label+' sample, '+count+' sessions</th></tr>'+
    rows.map(([gap,a,b])=>'<tr><th scope="row">'+gap+'</th>'+share(a)+share(b)+'</tr>').join('\n')+'</tbody>';
}
const records = sample('First','2,995',[
  ['Under 1 min',98,10],['1 to 5 min',94,8],['5 min or more',67,27]
]) + sample('Second','10,961',[
  ['Under 1 min',99,71],['1 to 5 min',96,38],['5 to 60 min',80,27],['1 hr or more',26,6]
]);

const trials = [
  ['Stay','A → A',99],['Switch','A → B',0],['Second name','A → A′',99],['Come back','A → B → A',99]
].map(([label,sequence,value]) =>
  '<div><span>'+label+'</span><span aria-hidden="true">'+sequence+'</span>'+
  blocks(value,true)+'<span>'+value+'%</span></div>'
).join('\n');

function dollars(v) {return '$'+v.toFixed(Number.isInteger(v*100) ? 2 : 3)}
const rates = [['Input','input'],['Output','output'],['Cached input','cached']].map(([label,key]) =>
  '<tr><th scope="row">'+label+'</th><td>'+dollars(models.sol[key])+'</td><td>'+
    dollars(models.glm[key])+'</td></tr>').join('\n');
const replacements = {
  records, trials, rates,
  css:[font('Newsreader'),font('Inter'),read('site.css')].join('\n'),
  costs:read('costs.js'), script:read('site.js')
};
const html = read('page.html').replace(/<!-- (\w+) -->/g,(_,id)=>{
  if (!(id in replacements)) throw new Error('Missing component '+id);
  return replacements[id];
}).replace(/<!-- blocks (\d+) -->/g, (_,n)=>blocks(Number(n)));
fs.mkdirSync('../docs',{recursive:true});
fs.writeFileSync('../docs/index.html',html);
