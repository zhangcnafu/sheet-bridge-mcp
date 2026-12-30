<script setup>
import { ref } from 'vue'

const viewer = ref()
const description = 'AI 客户端通过 cli.py 的 serve 命令启动 server.py，终端通过同一个 cli.py 直接调用记录服务。service.py 包含 6 个工具方法，访问工作表时按配置选择本地 JSON 或 Excel Online 适配器。'
const nodes = [
  [285, 10, 268, 'AI 客户端', 'Agent · 通用或业务 Skill', 'source'],
  [675, 10, 268, '终端', '命令行操作', 'source'],
  [285, 108, 268, 'cli.py', 'sheet-bridge serve', 'module'],
  [675, 108, 268, 'cli.py', 'sheet-bridge call / check', 'module'],
  [285, 206, 268, 'server.py', 'MCP · stdio', 'module'],
  [138, 312, 242, 'config.py', 'TOML · 表头与唯一键', 'registry'],
  [480, 312, 296, 'service.py', '包含 6 个工具方法', 'entry'],
  [822, 312, 242, 'journal.py', 'SQLite · 写入状态', 'registry'],
  [285, 494, 312, 'local_json.py', '本地文件读写', 'adapter'],
  [675, 494, 312, 'excel_web/', 'Playwright · 页面复用', 'adapter'],
  [285, 614, 268, 'JSON 工作簿', '离线示例与自动化测试', 'output'],
  [675, 614, 268, 'Excel Online', '无头 Chrome 或本机 CDP', 'output']
]
const arrows = [
  'M285 74 V104', 'M675 74 V104',
  'M285 172 V202',
  'M285 270 V281 Q285 291 295 291 H417 Q427 291 427 301 V308',
  'M675 172 V281 Q675 291 665 291 H543 Q533 291 533 301 V308',
  'M259 344 H328', 'M628 344 H697',
  'M480 454 H297 Q285 454 285 466 V490',
  'M480 454 H663 Q675 454 675 466 V490',
  'M285 558 V610', 'M675 558 V610'
]
</script>

<template>
  <figure class="architecture">
    <button class="preview" type="button" aria-label="放大系统架构图" @click="viewer.showModal()">
      <svg viewBox="0 0 960 692" role="img" :aria-label="description">
        <defs>
          <marker id="flow-tip" viewBox="0 0 10 10" refX="9" refY="5"
                  markerWidth="5" markerHeight="5" orient="auto">
            <path d="M0 0 10 5 0 10Z" fill="var(--wire)" />
          </marker>
        </defs>
        <g id="sheet-architecture" text-anchor="middle">
          <g class="adapter-layer">
            <rect x="54" y="410" width="852" height="170" rx="18" />
            <text x="80" y="446" text-anchor="start" class="name">平台适配层 · adapters/</text>
            <text x="880" y="446" text-anchor="end" class="detail">base.py · SheetSession 协议</text>
          </g>
          <path d="M480 376 V454" stroke="var(--wire)" stroke-width="2" />
          <g fill="none" stroke="var(--wire)" stroke-width="2" marker-end="url(#flow-tip)">
            <path v-for="d in arrows" :key="d" :d="d" />
          </g>
          <text x="691" y="244" text-anchor="start" class="detail">直接调用</text>
          <g v-for="[x,y,w,title,info,kind] in nodes" :key="title + x" :class="kind"
             :transform="'translate(' + x + ',' + y + ')'">
            <rect :x="-w/2" y="0" :width="w" height="64" rx="12" />
            <text y="26" class="name">{{ title }}</text>
            <text y="49" class="detail">{{ info }}</text>
          </g>
        </g>
      </svg>
    </button>
    <figcaption>
      <span>两侧的 cli.py 是同一个入口。MCP 服务启动后，客户端通过 stdio 发送请求。</span>
      <button type="button" @click="viewer.showModal()">放大查看 ↗</button>
    </figcaption>
    <dialog ref="viewer" aria-label="系统架构图" @click.self="viewer.close()">
      <form method="dialog"><button autofocus>关闭 ×</button></form>
      <div class="canvas">
        <svg viewBox="0 0 960 692" role="img" :aria-label="description">
          <use href="#sheet-architecture" />
        </svg>
      </div>
    </dialog>
  </figure>
</template>

<style scoped>
.architecture {
  --paper: var(--vp-c-bg);
  --wire: #6c888d;
  margin: 18px 0;
  padding: 12px;
  border: 1px solid var(--vp-c-divider);
  border-radius: 14px;
  background: var(--paper);
}
.preview, svg { display: block; width: 100%; }
.preview { cursor: zoom-in; }
rect { fill: var(--vp-c-bg-soft); stroke: var(--vp-c-divider); stroke-width: 1.5px; }
.source rect, .module rect { fill: var(--module-bg, #e7f3ff); stroke: var(--module-border, #bad9ec); }
.adapter-layer rect { fill: var(--vp-c-brand-soft); stroke: var(--vp-c-brand-2); }
.adapter rect { fill: var(--paper); stroke: var(--vp-c-brand-2); }
.adapter-layer .name, .adapter .name { fill: var(--vp-c-brand-1); }
.entry rect { fill: #067d83; stroke: #067d83; }
.output rect, .registry rect { fill: var(--vp-c-brand-soft); stroke: #89c8b9; }
.name { fill: var(--vp-c-text-1); font-size: 19px; font-weight: 650; }
.detail { fill: var(--vp-c-text-2); font-size: 16px; }
.source .name, .module .name { fill: var(--module-text, #125989); }
.registry .name, .output .name { fill: var(--vp-c-brand-1); }
.entry text { fill: white; }
:global(.dark .architecture) {
  --wire: #94afb4;
  --module-bg: #18374d;
  --module-border: #37637c;
  --module-text: #a5d8ff;
}
figcaption, form { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
figcaption { margin: 8px 4px 0; color: var(--vp-c-text-2); font-size: 13px; line-height: 1.5; }
button:not(.preview) { color: var(--vp-c-brand-1); font-weight: 600; white-space: nowrap; }
dialog { margin: auto; padding: 16px; background: var(--paper); border-radius: 14px; width: min(96vw, 110vh, 1240px); }
dialog::backdrop { background: rgb(8 22 32 / 65%); }
form { justify-content: flex-end; }
.canvas { overflow: auto; max-height: 80vh; }
.canvas svg { min-width: 840px; }
</style>
