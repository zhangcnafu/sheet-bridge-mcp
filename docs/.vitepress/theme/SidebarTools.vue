<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vitepress'

const route = useRoute()
const storageKey = 'sheet-bridge.sidebar.width'
const defaultWidth = 304
const minimumWidth = 260
const maximumWidth = 560
const width = ref(defaultWidth)
const limit = ref(maximumWidth)
const enabled = ref(false)
const dragging = ref(false)
const handle = ref()
let preferredWidth = defaultWidth
let originalWidth = defaultWidth

function measure() {
  const desktop = window.innerWidth >= 960
  limit.value = Math.max(minimumWidth, Math.min(maximumWidth, window.innerWidth - 640))
  enabled.value = desktop && !!document.querySelector('.VPSidebar')
  width.value = Math.round(Math.max(minimumWidth, Math.min(limit.value, preferredWidth)))
  document.documentElement.style.setProperty('--vp-sidebar-width', width.value + 'px')
}
function setWidth(value, persist = true) {
  preferredWidth = Number.isFinite(value) ? value : defaultWidth
  measure()
  preferredWidth = width.value
  if (persist) {
    try { localStorage.setItem(storageKey, String(preferredWidth)) } catch {}
  }
}
function begin(event) {
  if (event.button !== 0 || !enabled.value) return
  originalWidth = preferredWidth
  dragging.value = true
  document.body.classList.add('sidebar-resizing')
  event.currentTarget.setPointerCapture(event.pointerId)
  event.preventDefault()
}
function move(event) {
  if (dragging.value) setWidth(event.clientX, false)
}
function finish(event) {
  if (!dragging.value) return
  dragging.value = false
  document.body.classList.remove('sidebar-resizing')
  if (event && handle.value?.hasPointerCapture(event.pointerId)) handle.value.releasePointerCapture(event.pointerId)
  setWidth(width.value)
}
function cancel(event) {
  if (!dragging.value) return
  setWidth(originalWidth, false)
  finish(event)
}
function keyboard(event) {
  const step = event.shiftKey ? 40 : 10
  let value
  if (event.key === 'ArrowLeft') value = width.value - step
  if (event.key === 'ArrowRight') value = width.value + step
  if (event.key === 'Home') value = minimumWidth
  if (event.key === 'End') value = limit.value
  if (value === undefined) return
  event.preventDefault()
  setWidth(value)
}
function escape(event) {
  if (event.key === 'Escape' && dragging.value) cancel()
}
async function refresh() {
  await nextTick()
  measure()
}
watch(() => route.path, refresh)
onMounted(() => {
  try {
    const saved = Number(localStorage.getItem(storageKey))
    if (Number.isFinite(saved) && saved >= minimumWidth && saved <= maximumWidth) preferredWidth = saved
  } catch {}
  refresh()
  window.addEventListener('resize', refresh)
  document.addEventListener('keydown', escape)
})
onBeforeUnmount(() => {
  document.body.classList.remove('sidebar-resizing')
  window.removeEventListener('resize', refresh)
  document.removeEventListener('keydown', escape)
})
</script>

<template>
  <div
    v-if="enabled"
    ref="handle"
    class="sidebar-resize-handle"
    :class="{ dragging }"
    role="separator"
    tabindex="0"
    aria-label="调整目录栏宽度，左右方向键调整，双击恢复默认"
    aria-orientation="vertical"
    aria-controls="VPSidebarNav"
    :aria-valuemin="minimumWidth"
    :aria-valuemax="limit"
    :aria-valuenow="width"
    :aria-valuetext="width + ' 像素'"
    @pointerdown="begin"
    @pointermove="move"
    @pointerup="finish"
    @pointercancel="cancel"
    @lostpointercapture="finish"
    @keydown="keyboard"
    @dblclick="setWidth(defaultWidth)"
  />
</template>
