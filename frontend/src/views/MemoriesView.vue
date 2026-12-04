<script setup>
import { computed, onMounted, ref } from 'vue'
import { memoryApi } from '../api'
import { apiError } from '../api/client'
import AppIcon from '../components/AppIcon.vue'

const KINDS = [
  { value: 'fact', label: '事实' },
  { value: 'preference', label: '偏好' },
  { value: 'concern', label: '关注点' },
  { value: 'goal', label: '目标' }
]

const memories = ref([])
const loading = ref(true)
const saving = ref(false)
const error = ref('')
const notice = ref('')
const content = ref('')
const kind = ref('fact')

const groups = computed(() =>
  KINDS.map((item) => ({
    ...item,
    items: memories.value.filter((memory) => memory.kind === item.value)
  })).filter((group) => group.items.length)
)

onMounted(load)

async function load() {
  loading.value = true
  error.value = ''
  try {
    const { data } = await memoryApi.list()
    memories.value = data
  } catch (e) {
    error.value = apiError(e)
  } finally {
    loading.value = false
  }
}

async function submit() {
  const text = content.value.trim()
  if (!text) {
    notice.value = '先写一句要记住的话'
    return
  }
  saving.value = true
  error.value = ''
  try {
    await memoryApi.create({ content: text, kind: kind.value })
    content.value = ''
    notice.value = '已记住，下一轮对话会自动带上'
    await load()
  } catch (e) {
    error.value = apiError(e)
  } finally {
    saving.value = false
  }
}

async function remove(item) {
  if (!window.confirm(`删除这条记忆？\n\n${item.content}`)) return
  error.value = ''
  try {
    await memoryApi.remove(item.id)
    memories.value = memories.value.filter((memory) => memory.id !== item.id)
    notice.value = '已删除，之后的对话不会再引用它'
  } catch (e) {
    error.value = apiError(e)
  }
}

function kindLabel(value) {
  return KINDS.find((item) => item.value === value)?.label || value
}

function dateText(value) {
  return String(value || '').slice(0, 10)
}
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <p class="page-desc">
          这些是模型和你一起记住的长期信息，保存在你的账号下，换会话、重新登录都还在；
          记错了随时可以删除，删除后不会再出现在回答里。
        </p>
      </div>
      <button class="btn ghost small" :disabled="loading" @click="load">
        <AppIcon name="refresh" :size="14" />
        刷新
      </button>
    </div>

    <div v-if="error" class="error" style="margin-bottom: 14px">{{ error }}</div>
    <div v-if="notice" class="notice" style="margin-bottom: 14px">{{ notice }}</div>

    <section class="card" style="margin-bottom: 16px">
      <div class="card-title"><AppIcon name="plus" :size="17" /> 手动记一条</div>
      <div class="field">
        <label>内容</label>
        <input
          v-model="content"
          class="input"
          maxlength="200"
          placeholder="例：孩子对吹风机的声音特别敏感"
          @keyup.enter="submit"
        />
      </div>
      <div class="row" style="margin-top: 12px">
        <select v-model="kind" class="select" style="max-width: 150px">
          <option v-for="item in KINDS" :key="item.value" :value="item.value">
            {{ item.label }}
          </option>
        </select>
        <button class="btn" :disabled="saving" @click="submit">
          <AppIcon name="check" :size="15" />
          {{ saving ? '保存中…' : '记住' }}
        </button>
      </div>
      <p class="hint" style="margin-top: 10px">
        接入真实模型后，家长在对话里说「记住…」时模型也会通过工具自己写入，不用手动加。
      </p>
    </section>

    <section class="card">
      <div class="card-title">
        <AppIcon name="memory" :size="17" /> 已记住的（{{ memories.length }}）
      </div>

      <div v-if="loading" class="hint">正在加载…</div>

      <div v-else-if="!memories.length" class="empty-memory">
        <AppIcon name="memory" :size="30" />
        <p>还没有长期记忆。</p>
        <p class="hint">
          在「AI 康复答疑」聊几次后，模型会把稳定的偏好和孩子特点记下来；也可以在上面手动添加。
        </p>
      </div>

      <template v-else>
        <div v-for="group in groups" :key="group.value" class="memory-group">
          <div class="memory-group-title">{{ group.label }} · {{ group.items.length }}</div>
          <div v-for="item in group.items" :key="item.id" class="memory-item">
            <div class="memory-main">
              <span class="memory-kind">{{ kindLabel(item.kind) }}</span>
              <span class="memory-text">{{ item.content }}</span>
            </div>
            <div class="memory-side">
              <span class="memory-date">{{ dateText(item.updated_at || item.created_at) }}</span>
              <button class="icon-btn" title="删除这条记忆" @click="remove(item)">
                <AppIcon name="trash" :size="15" />
              </button>
            </div>
          </div>
        </div>
      </template>
    </section>
  </div>
</template>
