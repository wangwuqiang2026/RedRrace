<script setup lang="ts">
// 资料汇编中的表格（文物文献、大事记、口径差异、来源索引）统一渲染。
// 单元格里的 **加粗** 与裸 URL 由 richParts 转成强调文本与外链，字句不改。
import type { YishiTable } from '../data/yishi-college'
import { richParts } from '../lib/yishi-rich'

defineProps<{ table: YishiTable }>()
</script>

<template>
  <div class="table-wrap">
    <table class="data-table">
      <thead>
        <tr>
          <th v-for="(head, i) in table.headers" :key="i" scope="col">{{ head }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(row, ri) in table.rows" :key="ri">
          <td v-for="(cell, ci) in row" :key="ci">
            <template v-for="(part, pi) in richParts(cell)" :key="pi">
              <a
                v-if="part.url"
                :href="part.url"
                target="_blank"
                rel="noopener noreferrer"
                class="cell-link"
                >{{ part.text }}</a
              >
              <strong v-else-if="part.strong">{{ part.text }}</strong>
              <template v-else>{{ part.text }}</template>
            </template>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.table-wrap {
  width: 100%;
  overflow-x: auto;
  border: 1px solid var(--dm-line);
  border-radius: var(--dm-radius);
  background: var(--dm-bg-glass);
}
.data-table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-meta);
  line-height: var(--line-height-meta);
}
.data-table th,
.data-table td {
  padding: var(--space-2) var(--space-3);
  text-align: left;
  vertical-align: top;
  border-bottom: 1px solid var(--dm-line);
}
.data-table th {
  color: var(--dm-gold);
  font-weight: var(--fw-semibold);
  white-space: nowrap;
  background: var(--dm-red-wash);
}
.data-table tr:last-child td {
  border-bottom: none;
}
.data-table tbody tr:hover {
  background: var(--dm-red-wash);
}
.data-table strong {
  color: var(--dm-ink);
  font-weight: var(--fw-semibold);
}
.cell-link {
  color: var(--dm-cyan);
  text-decoration: none;
  overflow-wrap: anywhere;
}
.cell-link:hover {
  text-decoration: underline;
}
.cell-link:focus-visible {
  outline: 2px solid var(--dm-focus);
  outline-offset: 2px;
}
</style>
