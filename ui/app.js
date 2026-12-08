let Y = [];
let OFF = [];
let UNI = [];
let D = {};
let TOP_COMP = [];
let RANKINGS = null;
let yr = -1;
let dp = 'All';

const DC = ['#4338ca','#e0457b','#0f9d8f','#e9a60c','#9b5de5','#2bb3d4','#f2766b','#7fb92a','#1f7a8c','#fb923c','#6d7cff'];
const $ = selector => document.querySelector(selector);
const sum = values => values.reduce((total, value) => total + value, 0);
const fmt = value => Number(value).toLocaleString('en-IN');
const tip = $('#tip');

function esc(value) {
 return String(value).replace(/[&<>"']/g, char => ({
  '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'
 }[char]));
}

document.addEventListener('mousemove', event => {
 const target = event.target.closest('[data-tip]');
 if (target) {
  tip.innerHTML = target.dataset.tip;
  tip.style.opacity = 1;
  tip.style.left = Math.min(event.clientX + 14, innerWidth - 190) + 'px';
  tip.style.top = event.clientY + 14 + 'px';
 } else {
  tip.style.opacity = 0;
 }
});

$('#theme').onclick = () => {
 const root = document.documentElement;
 root.dataset.theme = root.dataset.theme === 'dark' ? 'light' : 'dark';
};

const K = [
 ['Total offers','--c1','--c2','M3 7h18v13H3zM8 7V4h8v3'],
 ['Unique placed students','--v1','--v2','M16 20v-2a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v2M9.5 10a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM21 20v-2a4 4 0 0 0-3-3.9'],
 ['Recruiting companies','--a1','--a2','M4 21V6l8-3 8 3v15M9 21v-5h6v5M9 9h1M14 9h1M9 12h1M14 12h1'],
 ['Departments','--e1','--e2','M3 9l9-5 9 5-9 5zM7 12v5c3 2 7 2 10 0v-5']
];

function renderKpis(values) {
 $('#kpis').innerHTML = K.map((item, index) =>
  `<div class="glass kpi" style="--a:var(${item[1]});--b:var(${item[2]})"><div class="ico"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="${item[3]}"/></svg></div><div class="v sk" id="kv${index}">0000</div><div class="l">${item[0]}</div></div>`
 ).join('');
 setTimeout(() => values.forEach((value, index) => {
  const element = $('#kv' + index);
  if (!element) return;
  element.classList.remove('sk');
  const started = performance.now();
  (function animate(now) {
   const progress = Math.min(1, (now - started) / 900);
   element.textContent = fmt(Math.round(value * (1 - Math.pow(1 - progress, 3))));
   if (progress < 1) requestAnimationFrame(animate);
  })(started);
 }), 300);
}

const B = (text, color) => `<span class="bd" style="--t:${color}">${text}</span>`;
const bl='#8b5cf6',vi='#8b5cf6',am='#e9a60c',te='#4338ca',pk='#e0457b',gr='#0f9d8f';

function highlightAnswer(text) {
 let html = esc(text);
 html = html.replace(/\b(202[2-5][-–]2[3-6])\b/g, match => B(match, am));
 html = html.replace(/\b(CSE|ECE|ISE|CIVIL|Mechanical|MBA|MCA|BCA|CSBS|AI|DS)\b/g, match => B(match, bl));
 html = html.replace(/\b(\d+(?:,\d+)?\s+(?:unique\s+placed\s+students?|placed\s+students?|total\s+offers?|offers?))\b/gi, match => B(match, pk));
 return html;
}

function showAnswer(question, answer, facts, highlight) {
 const list = Array.isArray(facts) ? facts : [];
 const answerHtml = highlight ? highlightAnswer(answer) : esc(answer);
 const factsHtml = list.length
  ? `<details><summary>Facts used (${list.length})</summary><div class="facts">${list.map((fact, index) => `<span class="fc" style="--t:${[bl,vi,am,gr][index % 4]}">${esc(fact)}</span>`).join('')}</div></details>`
  : '';
 $('#ans').innerHTML = `<div class="q">${esc(question)}</div><p>${answerHtml}</p>${factsHtml}`;
 $('#ans').querySelectorAll('.bd').forEach((badge, index) => {
  badge.style.animationDelay = (.15 + index * .06) + 's';
 });
}

const QUESTIONS = [
 'Which company hired the most CSE students in 2024-25?',
 'How did ECE placements change over four years?',
 'Compare CSE and ECE placements across all four years.',
 'What is the difference between total offers and placed students?'
];
const CHIP_COLORS = [te,vi,am,pk];
$('#chips').innerHTML = QUESTIONS.map((question, index) =>
 `<button class="chip" style="--t:${CHIP_COLORS[index]}" data-i="${index}">${esc(question)}</button>`
).join('');

let latestChatRequest = 0;
async function ask(text) {
 const question = text.trim();
 if (!question) return;
 const requestId = ++latestChatRequest;
 $('#empty').style.opacity = .55;
 $('#ans').innerHTML = `<div class="q">${esc(question)}</div><div class="eq"><i></i><i></i><i></i><i></i><i></i></div><div class="sk" style="height:14px;width:80%"></div>`;
 try {
  const response = await fetch('/chat', {
   method: 'POST',
   headers: {'Content-Type':'application/json'},
   body: JSON.stringify({query:question})
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || 'PlacementPulse could not answer this question.');
  if (requestId !== latestChatRequest) return;
  showAnswer(question, data.answer, data.facts_used, data.status === 'ok');
  $('#empty').style.opacity = data.status === 'ok' ? .55 : 1;
 } catch (error) {
  if (requestId !== latestChatRequest) return;
  showAnswer(question, error instanceof Error ? error.message : 'Unable to reach PlacementPulse. Please try again.', []);
  $('#empty').style.opacity = 1;
 }
}

$('#chips').onclick = event => {
 const chip = event.target.closest('.chip');
 if (!chip) return;
 const question = QUESTIONS[Number(chip.dataset.i)];
 $('#q').value = question;
 ask(question);
};
$('#ask').onclick = () => ask($('#q').value);
$('#q').onkeydown = event => {
 if (event.key === 'Enter') ask(event.target.value);
};
showAnswer('Ready when you are','Ask a placement question or choose an example to see a grounded answer and its retrieved facts.',[]);

function line(element, series, options) {
 if (!series.length || !Y.length) {
  element.textContent = 'No chart data is available.';
  return;
 }
 const width = 560, height = 250, pad = {left:38,right:16,top:14,bottom:28};
 const max = Math.ceil(Math.max(...series.flatMap(item => item.values), 10) * 1.1 / 10) * 10 || 10;
 const x = index => pad.left + index * (width - pad.left - pad.right) / Math.max(1, Y.length - 1);
 const y = value => height - pad.bottom - value / max * (height - pad.top - pad.bottom);
 let content = '';
 for (let index = 0; index <= 4; index++) {
  const lineY = y(max * index / 4);
  content += `<line x1="${pad.left}" x2="${width-pad.right}" y1="${lineY}" y2="${lineY}" stroke="var(--line)"/><text x="${pad.left-6}" y="${lineY+4}" text-anchor="end">${Math.round(max*index/4)}</text>`;
 }
 Y.forEach((year, index) => {
  content += `<text x="${x(index)}" y="${height-8}" text-anchor="middle">${esc(year)}</text>`;
 });
 let definitions = '';
 series.forEach((item, index) => {
  const points = item.values.map((value, pointIndex) => [x(pointIndex), y(value)]);
  const path = points.map((point, pointIndex) => (pointIndex ? 'L' : 'M') + point[0] + ' ' + point[1]).join('');
  if (options && options.area) {
   definitions += `<linearGradient id="ga${index}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${item.color}" stop-opacity=".4"/><stop offset="1" stop-color="${item.color}" stop-opacity="0"/></linearGradient>`;
   content += `<path class="ar" d="${path}L${x(Y.length-1)} ${height-pad.bottom}L${x(0)} ${height-pad.bottom}Z" fill="url(#ga${index})"/>`;
  }
  content += `<path class="dr" pathLength="1" d="${path}" fill="none" stroke="${item.color}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>`;
  points.forEach((point, pointIndex) => {
   const label = `<b>${esc(item.name)}</b><br>${esc(Y[pointIndex])}: ${item.values[pointIndex]}`;
   content += `<circle class="pt" cx="${point[0]}" cy="${point[1]}" r="5" fill="var(--bg)" stroke="${item.color}" stroke-width="2.5"/><circle cx="${point[0]}" cy="${point[1]}" r="14" fill="transparent" data-tip="${label}"/>`;
  });
 });
 element.innerHTML = `<svg viewBox="0 0 ${width} ${height}" width="100%"><defs>${definitions}</defs>${content}</svg>`;
}

function renderDepartmentDonut() {
 const departments = Object.entries(D).map(([name, data]) => [name, sum(data.offers)]);
 const total = sum(OFF);
 if (!total) return;
 let offset = 0;
 const radius = 62, circumference = 2 * Math.PI * radius;
 const arcs = departments.map(([name, offers], index) => {
  const fraction = offers / total;
  const color = DC[index % DC.length];
  const arc = `<circle cx="80" cy="80" r="${radius}" fill="none" stroke="${color}" stroke-width="16" stroke-linecap="round" stroke-dasharray="${Math.max(0,fraction*circumference-5)} ${circumference}" stroke-dashoffset="${-offset*circumference-2.5}" data-tip="<b>${esc(name)}</b><br>${offers} offers (${(fraction*100).toFixed(1)}%)"/>`;
  offset += fraction;
  return arc;
 }).join('');
 const labels = departments.map(([name, offers], index) =>
  `<span><i style="background:${DC[index % DC.length]}"></i>${esc(name)} ${Math.round(offers/total*100)}%</span>`
 ).join('');
 $('#c4').innerHTML = `<svg viewBox="0 0 160 160" width="190" height="190" style="transform:rotate(-90deg)">${arcs}<g style="transform:rotate(90deg);transform-origin:80px 80px"><text x="80" y="82" text-anchor="middle" style="font:700 24px var(--num);fill:var(--ink)">${fmt(total)}</text><text x="80" y="98" text-anchor="middle">total offers</text></g></svg><div class="dl">${labels}</div>`;
}

function renderRankings() {
 if (!RANKINGS) return;
 const year = yr < 0 ? null : Y[yr];
 const companyData = dp === 'All'
  ? (year ? RANKINGS.by_year[year] : RANKINGS.overall)
  : (year
   ? RANKINGS.by_department[dp].by_year[year]
   : RANKINGS.by_department[dp].overall);
 if (!companyData) return;
 const uniqueCompanies = Object.fromEntries(companyData.companies_by_unique_placed.map(item => [item.company, item.unique_placed_students]));
 const companyRows = companyData.companies_by_offers.slice(0, 15).map(item =>
  [item.company, item.total_offers, uniqueCompanies[item.company] || 0]
 );
 let departmentRows;
 if (year) {
  const yearData = RANKINGS.by_year[year];
  const uniqueDepartments = Object.fromEntries(yearData.departments_by_unique_placed.map(item => [item.department, item.unique_placed_students]));
  departmentRows = yearData.departments_by_offers
   .filter(item => dp === 'All' || item.department === dp)
   .map(item => [item.department, item.total_offers, uniqueDepartments[item.department] || 0]);
 } else {
  departmentRows = Object.entries(D)
   .filter(([name]) => dp === 'All' || name === dp)
   .map(([name, data]) => [name, sum(data.offers), sum(data.unique)])
   .sort((a, b) => b[1] - a[1]);
 }
 const table = (rows, heading) => {
  const maximum = Math.max(...rows.map(row => row[1]), 1);
  return `<thead><tr><th>#</th><th>${heading}</th><th class="r">Total offers</th><th class="r">Unique placed</th></tr></thead><tbody>${rows.map((row,index) => `<tr><td><span class="rk ${['g1','g2','g3'][index]||''}">${index+1}</span></td><td>${esc(row[0])}<div class="mb"><i style="width:${row[1]/maximum*100}%"></i></div></td><td class="r">${fmt(row[1])}</td><td class="r">${fmt(row[2])}</td></tr>`).join('')}</tbody>`;
 };
 $('#t1').innerHTML = table(companyRows, 'Company');
 $('#t2').innerHTML = table(departmentRows, 'Department');
}

async function loadDashboard() {
 try {
  const [chartsResponse, rankingsResponse] = await Promise.all([
   fetch('/api/charts'), fetch('/api/rankings')
  ]);
  if (!chartsResponse.ok || !rankingsResponse.ok) throw new Error('Unable to load PlacementPulse dashboard data.');
  const [charts, rankings] = await Promise.all([chartsResponse.json(), rankingsResponse.json()]);
  RANKINGS = rankings;
  Y = charts.years;
  OFF = charts.year_totals.map(item => item.total_offers);
  UNI = charts.year_totals.map(item => item.unique_placed_students);
  D = {};
  Object.entries(charts.department_trends).forEach(([name, values]) => {
   D[name] = {
    offers: values.map(item => item.total_offers),
    unique: values.map(item => item.unique_placed_students)
   };
  });
  TOP_COMP = charts.top_companies || [];
  const kpis = charts.kpis;
  renderKpis([kpis.total_offers,kpis.unique_placed_students,kpis.distinct_companies,kpis.distinct_departments]);
  line($('#c1'),[
   {name:'Total offers',color:'#4338ca',values:OFF},
   {name:'Unique placed students',color:'#e0457b',values:UNI}
  ],{area:true});
  const departments = Object.keys(D);
  const active = new Set(['CSE','ECE','ISE','Mechanical','MBA'].filter(name => D[name]));
  $('#leg').innerHTML = departments.map((name,index) =>
   `<button class="lg ${active.has(name)?'':'off'}" style="--c:${DC[index%DC.length]}" data-n="${esc(name)}"><i></i>${esc(name)}</button>`
  ).join('');
  const drawDepartments = () => line($('#c2'), departments
   .filter(name => active.has(name))
   .map(name => ({name,color:DC[departments.indexOf(name)%DC.length],values:D[name].offers})));
  $('#leg').onclick = event => {
   const button = event.target.closest('.lg');
   if (!button) return;
   const name = button.dataset.n;
   active.has(name) ? active.delete(name) : active.add(name);
   button.classList.toggle('off', !active.has(name));
   if (!active.size) {
    active.add(name);
    button.classList.remove('off');
   }
   drawDepartments();
  };
  drawDepartments();
  const top = TOP_COMP.slice(0,7);
  const maxOffers = top.length ? top[0].total_offers : 1;
  $('#c3').innerHTML = top.map(company =>
   `<div class="br"><span>${esc(company.company)}</span><div class="t"><div class="f" style="width:${company.total_offers/maxOffers*100}%" data-tip="<b>${esc(company.company)}</b><br>${company.total_offers} offers">${company.total_offers}</div></div></div>`
  ).join('');
  renderDepartmentDonut();
  $('#yseg').innerHTML = ['All',...Y].map((year,index) =>
   `<button data-y="${index-1}" class="${index?'':'on'}">${esc(year)}</button>`
  ).join('');
  $('#dsel').innerHTML = ['All',...departments].map(name =>
   `<option value="${esc(name)}">${name === 'All' ? 'All departments' : esc(name)}</option>`
  ).join('');
  $('#yseg').onclick = event => {
   const button = event.target.closest('button');
   if (!button) return;
   yr = Number(button.dataset.y);
   [...$('#yseg').children].forEach(child => child.classList.toggle('on', child === button));
   renderRankings();
  };
  $('#dsel').onchange = event => {
   dp = event.target.value === 'All' ? 'All' : event.target.value;
   renderRankings();
  };
  renderRankings();
  const names = [...TOP_COMP.map(company => company.company),`${kpis.distinct_companies} recruiting companies`,`${kpis.distinct_departments} departments`,`${Y.length} academic years`];
  const ticker = names.map((name,index) => `<span style="--t:${DC[index%DC.length]}">${esc(name)}</span>`).join('');
  $('#trk').innerHTML = ticker + ticker;
 } catch (error) {
  console.error('Dashboard load error:', error);
  const message = 'Dashboard data unavailable. Open PlacementPulse through its Python server or Render URL.';
  ['#c1','#c2','#c3','#c4'].forEach(selector => {
   $(selector).textContent = message;
  });
  ['#t1','#t2'].forEach(selector => {
   $(selector).innerHTML = `<tbody><tr><td colspan="4">${esc(message)}</td></tr></tbody>`;
  });
  $('#kpis').querySelectorAll('.v').forEach(element => {
   element.classList.remove('sk');
   element.textContent = '-';
  });
 }
}

loadDashboard();
const observer = new IntersectionObserver(entries => entries.forEach(entry => {
 if (entry.isIntersecting) {
  const target = entry.target;
  target.classList.add('vis');
  observer.unobserve(target);
  setTimeout(() => target.classList.remove('rv','vis'), 1200);
 }
}), {threshold:.1});
document.querySelectorAll('.glass:not(.tool):not(.tbw),.wrap>h2:not(#rk)').forEach(element => {
 element.classList.add('rv');
 element.style.setProperty('--d',[...element.parentNode.children].indexOf(element)%4*.09+'s');
 observer.observe(element);
});

let promptIndex = 0, characterIndex = 0;
(function typePrompt() {
 const input = $('#q');
 if (input.value || document.activeElement === input) {
  setTimeout(typePrompt, 1500);
  return;
 }
 const prompt = QUESTIONS[promptIndex];
 characterIndex++;
 input.placeholder = prompt.slice(0, characterIndex) + '|';
 if (characterIndex >= prompt.length) {
  characterIndex = 0;
  promptIndex = (promptIndex + 1) % QUESTIONS.length;
  setTimeout(typePrompt, 2200);
  return;
 }
 setTimeout(typePrompt, 45);
})();
