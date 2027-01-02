<template>
  <figure class="shore-art">
    <svg viewBox="0 0 200 200" aria-hidden="true" fill="none" stroke="currentColor">
      <circle cx="100" cy="100" r="86" stroke-dasharray="1 6"/>
      <circle cx="100" cy="100" r="73" stroke-opacity=".38"/>
      <ellipse cx="100" cy="100" rx="104" ry="34" transform="rotate(-38 100 100)" stroke-opacity=".6"/>
      <path d="M36 31l2 9 6 2-6 2-2 9-2-9-6-2 6-2zM170 140l2 7 5 2-5 2-2 7-2-7-5-2 5-2z" fill="#ffe3ae" stroke="none"/>
    </svg>
    <img src="./shore-standing.webp" width="696" height="960" alt="守岸人立绘" />
    <figcaption>守岸人</figcaption>
  </figure>
</template>

<style scoped>
.shore-art { position:relative; isolation:isolate; margin:0; width:100%; flex:1 1 300px; min-height:150px; overflow:hidden; background:radial-gradient(ellipse closest-side,#368de550,transparent); }
.shore-art svg { position:absolute; width:100%; height:100%; color:#8bcaff8c; }
.shore-art img { position:absolute; inset:0 0 12px 3%; width:97%; height:calc(100% - 12px); object-fit:contain; filter:drop-shadow(0 2px 8px #529cff44); }
figcaption { position:absolute; inset:auto 0 0; display:flex; align-items:center; gap:10px; color:#eed4a4; font:14px/20px var(--font-display); letter-spacing:.32em; text-indent:.32em; }
figcaption::before,figcaption::after { content:''; flex:1; height:1px; background:linear-gradient(90deg,transparent,#e5cb96aa); }
figcaption::after { transform:scaleX(-1); }
@media(max-width:1120px){ .shore-art { min-height:90px; max-height:140px; } figcaption { display:none; } }
@media(max-width:720px){ .shore-art { display:none; } }
</style>
