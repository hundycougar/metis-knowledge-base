const ICONS={
 terminal:'<rect x="2.5" y="4" width="19" height="16" rx="2"/><path d="M6.5 9l3 3-3 3M11.5 15.5h6"/>',
 mindmap:'<circle cx="12" cy="12" r="3"/><circle cx="4.5" cy="5" r="2"/><circle cx="19.5" cy="5" r="2"/><circle cx="4.5" cy="19" r="2"/><circle cx="19.5" cy="19" r="2"/><path d="M9.8 9.8L6 6.4M14.2 9.8L18 6.4M9.8 14.2L6 17.6M14.2 14.2L18 17.6"/>',
 today:'<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/><circle cx="12" cy="15.5" r="2"/>',
 inbox:'<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 13.5h5l1.5 2.5h5l1.5-2.5h5"/><path d="M12 7v5M9.5 9.5L12 12l2.5-2.5"/>',
 tasks:'<rect x="3.5" y="3.5" width="17" height="17" rx="2"/><path d="M7.5 12l3 3 6-6.5"/>',
 notes:'<path d="M6 2.5h9l4 4V21.5H6z"/><path d="M15 2.5v4h4M9 11h7M9 14.5h7M9 18h4"/>',
 grooming:'<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M8.4 7.8L20 18.5M8.4 16.2L20 5.5"/>',
 activity:'<path d="M2.5 12h4l2.5-6 4 12 2.5-6h6"/>',
 planning:'<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h5"/>',
 jobs:'<circle cx="12" cy="12" r="3.2"/><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1"/>',
 item:'<path d="M6 2.5h9l4 4V21.5H6z"/><path d="M15 2.5v4h4"/>',
 min:'<path d="M6 9.5l6 6 6-6"/>',max:'<path d="M6 15l6-6 6 6"/>',restore:'<path d="M9 4v5H4M15 20v-5h5"/>',close:'<path d="M6 6l12 12M18 6L6 18"/>',
 search:'<circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.2-4.2"/>',
 theme:'<circle cx="12" cy="12" r="8"/><path d="M12 4v16" /><path d="M12 4a8 8 0 0 1 0 16z" fill="currentColor"/>',
 reset:'<path d="M4 12a8 8 0 1 0 2.4-5.7"/><path d="M4 4v4h4"/>',tile:'<rect x="3" y="3" width="8" height="8"/><rect x="13" y="3" width="8" height="8"/><rect x="3" y="13" width="8" height="8"/><rect x="13" y="13" width="8" height="8"/>',
 retro:'<path d="M3 6h18M3 10h18M3 14h18M3 18h18"/>',
};
const TILE={terminal:['#454b61','#1d202c'],mindmap:['#a184ff','#5f45e6'],today:['#ff9470','#ee4f72'],inbox:['#5cc0ff','#3a6ff0'],tasks:['#4fdba2','#11a07a'],notes:['#ffd774','#f09a35'],grooming:['#ff8ccc','#d4428c'],jobs:['#a3aec4','#5b6680'],activity:['#7ee081','#1f9d55'],planning:['#9ecbff','#3d6fd8']};
function shade(hex,f){const n=parseInt(hex.slice(1),16);const c=[n>>16,(n>>8)&255,n&255].map(v=>Math.round(v*f));return'#'+c.map(v=>v.toString(16).padStart(2,'0')).join('');}
function tile(kind,cls='',color){const g=TILE[kind]||[color||'#8a90a6',shade(color||'#8a90a6',.62)];return `<span class="tile ${cls}" style="--g1:${g[0]};--g2:${g[1]}">${icon(TILE[kind]?kind:'item',cls?2.1:1.8)}</span>`;}
const icon=(n,sw=1.7)=>`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[n]||ICONS.item}</svg>`;
