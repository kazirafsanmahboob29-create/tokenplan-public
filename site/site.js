(() => {
  const {compare, task, models} = switching;
  const get = id => document.getElementById(id);
  const context = get('context'), calls = get('calls'), kept = get('kept');
  const number = n => n.toLocaleString('en-US');
  const cents = usd => (usd*100).toFixed(2)+'¢';
  const amount = usd => usd < .00005 ? 'less than 0.01¢' : cents(usd);
  const requests = n => n+(n===1?' request':' requests');

  function blocks(element, cached) {
    element.querySelectorAll('i').forEach((tile,i)=>tile.classList.toggle('fresh',i>=cached));
  }

  const demo = get('demo');
  const toggle = demo.querySelector('button');
  let away = false;
  toggle.addEventListener('click',()=>{
    away = !away;
    blocks(demo,away ? 0 : 99);
    toggle.textContent = away ? 'Come back' : 'Switch models';
    get('action').textContent = away
      ? 'The new model reads the whole conversation fresh.'
      : 'Back on the original model, the old text is still cached.';
  });

  // The chart: one column per request, one block per equal slice of cost. Blocks above the line mean the move is still behind.
  const COLUMNS = 30, ROWS = 12, cells = get('cells'), grid = [];
  for (let row = 0; row < ROWS; row++) for (let col = 0; col < COLUMNS; col++) {
    const cell = document.createElement('i');
    cell.style.setProperty('--wait', col*14+'ms');
    cells.append(cell);
    grid.push(cell);
  }
  cells.addEventListener('click', event => {
    const box = cells.getBoundingClientRect();
    calls.value = Math.ceil((event.clientX-box.left)/box.width*COLUMNS);
    calculate();
  });

  function setSlider(input, label, value) {
    get(label).value = value;
    input.setAttribute('aria-valuetext', value);
    input.style.setProperty('--at', (input.value-input.min)/(input.max-input.min)*100+'%');
  }

  function calculate() {
    const model = models[document.querySelector('[name=move]:checked').value];
    const left = +calls.value;
    const {staying, moving, first} = compare({...task, context:+context.value}, models.sol, model, COLUMNS, +kept.value/100);
    const behind = moving.map((cost,i) => cost-staying[i]);
    const most = Math.max(0,...behind), least = Math.max(0,...behind.map(x => -x));
    let above = Math.round(ROWS*most/(most+least || 1));
    if (most > 0) above = Math.max(1,above);
    if (least > 0) above = Math.min(ROWS-1,above);
    const slice = Math.max(above ? most/above : 0, ROWS-above ? least/(ROWS-above) : 0) || 1;
    grid.forEach((cell,k) => {
      const row = Math.floor(k/COLUMNS), col = k%COLUMNS, size = Math.max(1,Math.round(Math.abs(behind[col])/slice));
      const on = behind[col] > 0 ? row < above && row >= above-size : row >= above && row < above+size;
      cell.className = (on ? behind[col] > 0 ? 'behind' : 'ahead' : '')+(col >= left ? ' later' : '')+(col === left-1 ? ' now' : '')+(row === above && above ? ' line' : '');
    });
    setSlider(context,'length',number(+context.value)+' tokens');
    setSlider(kept,'share',kept.value+'%');
    setSlider(calls,'count',String(left));
    const gap = behind[left-1];
    get('verdict').textContent = gap > 0 ? 'Stay on GPT-6.2 Sol' : 'Move to '+model.name;
    get('verdict').className = gap > 0 ? 'stay' : 'go';
    get('advice').textContent = 'With '+requests(left)+' left, moving costs '+amount(Math.abs(gap))+(gap > 0 ? ' more' : ' less')+
      ' ('+cents(moving[left-1])+' against '+cents(staying[left-1])+'). '+
      (first === null ? 'At these prices it never catches up.' : first === 1 && behind[COLUMNS-1] > 0 ? 'It starts out cheaper but falls behind as the conversation grows.' :
       first === 1 ? 'It is cheaper from the first request.' : 'It catches up at request '+first+'.');
    get('top').textContent = most > 0 ? 'Moving has cost more' : '';
    get('bottom').textContent = least > 0 ? 'Moving has cost less' : '';
  }
  document.querySelectorAll('#calculator input').forEach(input => input.addEventListener('input',calculate));
  calculate();

  // Definitions come from the glossary, so each is written once. Without this script the links still jump there.
  const tip = document.createElement('div');
  tip.className = 'tip';
  tip.id = 'tip';
  tip.setAttribute('role','tooltip');
  tip.hidden = true;
  document.body.append(tip);
  let open = null;
  function show(term) {
    if (open && open !== term) hide();
    open = term;
    tip.textContent = document.querySelector(term.getAttribute('href')).nextElementSibling.textContent;
    term.setAttribute('aria-describedby','tip');
    tip.hidden = false;
    const box = term.getClientRects()[0], edge = 16;
    const left = Math.min(Math.max(box.left,edge), document.documentElement.clientWidth-tip.offsetWidth-edge);
    const above = box.top > tip.offsetHeight+12;
    tip.style.left = left+scrollX+'px';
    tip.style.top = scrollY+(above ? box.top-tip.offsetHeight-8 : box.bottom+8)+'px';
  }
  function hide() {
    if (open) open.removeAttribute('aria-describedby');
    open = null;
    tip.hidden = true;
  }
  document.querySelectorAll('.term').forEach(term => {
    let touched = false;
    term.addEventListener('pointerdown', event => {touched = event.pointerType !== 'mouse'});
    term.addEventListener('mouseenter', () => show(term));
    term.addEventListener('mouseleave', event => {if (!touched && event.relatedTarget !== tip) hide()});
    term.addEventListener('focus', () => show(term));
    term.addEventListener('blur', hide);
    term.addEventListener('click', event => {if (touched) {event.preventDefault(); show(term)} else hide()});
  });
  tip.addEventListener('mouseleave', hide);
  document.addEventListener('keydown', event => {if (event.key === 'Escape') hide()});
  document.addEventListener('click', event => {if (open && !event.target.closest('.term,.tip')) hide()});
})();
