/* Memo page: the home view and Link mode, wired to the plugin's local JSON store. */
const { createApp, ref, computed, nextTick } = Vue;

const EMPTY_RULE = { frequency: 'once', weekdays: [], day: 1, month: 1 };

createApp({
  components: { 'topic-tree-picker': window.TopicTreePicker },
  setup() {
    const memos = ref([]);
    const memoCat = ref('memo');
    const showDone = ref(false);
    const memoModal = ref(false);
    const memoEdit = ref({});
    const memoSaving = ref(false);
    const memoSaveError = ref('');
    const memoStateError = ref('');
    const memoStateBusy = ref(false);
    const memoTopicOptions = ref([]);
    const memoTopicStatus = ref('current');
    const memoTitleInp = ref(null);
    const memoForm = ref({
      title: '', content: '', outcome: '', topic_id: '',
      category: 'memo', remind_at: '', recurrence: { ...EMPTY_RULE },
    });

    const filteredMemos = computed(() =>
      memos.value.filter(m => (m.category || 'memo') === memoCat.value));
    const undoneMemos = computed(() =>
      filteredMemos.value.filter(m => !m.done && !m.paused));
    const doneMemos = computed(() =>
      filteredMemos.value.filter(m => m.done || m.paused));

    async function loadMemos() {
      try {
        const response = await fetch('api/memos');
        const payload = await response.json();
        memos.value = payload.memos || [];
      } catch (error) {
        memos.value = [];
      }
    }

    async function loadMemoTopics() {
      try {
        const response = await fetch('api/topics');
        const payload = await response.json();
        memoTopicOptions.value = payload.topics || [];
        memoTopicStatus.value = 'current';
      } catch (error) {
        memoTopicStatus.value = 'unavailable';
      }
    }

    function switchCategory(event) {
      const next = event.target.value === '1' ? 'dev' : 'memo';
      if (memoCat.value === next) return;
      memoCat.value = next;
      loadMemos();
    }

    function goCalendar() {
      location.href = '/';
    }

    function recurrenceText(rule) {
      if (!rule) return '一次性';
      if (rule.frequency === 'daily') return '每天';
      if (rule.frequency === 'weekly') return '每周' + (rule.weekdays || []).map(d => '一二三四五六日'[d]).join('、');
      if (rule.frequency === 'monthly') return '每月' + rule.day + '日';
      if (rule.frequency === 'yearly') return '每年' + rule.month + '月' + rule.day + '日';
      return '一次性';
    }

    function openMemoModal(m) {
      if (m) {
        memoEdit.value = m;
        memoForm.value = {
          title: m.title,
          content: m.content,
          outcome: m.outcome || '',
          topic_id: m.topic_id || '',
          category: m.category || 'memo',
          remind_at: m.repeat_start_at || m.remind_at || '',
          recurrence: { ...EMPTY_RULE, ...m.recurrence, weekdays: [...(m.recurrence?.weekdays || [])] },
        };
      } else {
        memoEdit.value = {};
        memoForm.value = {
          title: '', content: '', outcome: '', topic_id: '',
          category: memoCat.value, remind_at: '', recurrence: { ...EMPTY_RULE },
        };
      }
      memoSaveError.value = '';
      memoModal.value = true;
      loadMemoTopics();
      nextTick(() => memoTitleInp.value?.focus());
    }

    function closeMemoModal() {
      if (!memoSaving.value) memoModal.value = false;
    }

    async function saveMemo() {
      const form = memoForm.value;
      if (memoSaving.value || !form.title.trim()) return;
      const rule = form.recurrence;
      const recurrence = { frequency: rule.frequency };
      if (rule.frequency === 'weekly') {
        recurrence.weekdays = rule.weekdays.map(Number);
      } else if (rule.frequency === 'monthly' || rule.frequency === 'yearly') {
        recurrence.day = Number(rule.day);
        if (rule.frequency === 'yearly') recurrence.month = Number(rule.month);
      }
      const payload = {
        title: form.title,
        content: form.content,
        outcome: form.outcome,
        category: form.category,
        remind_at: (form.remind_at || '').trim(),
        recurrence,
      };
      if (memoTopicStatus.value === 'current') payload.topic_id = form.topic_id || '';
      memoSaving.value = true;
      memoSaveError.value = '';
      try {
        const id = memoEdit.value.id;
        const response = await fetch(id ? 'api/memos/' + encodeURIComponent(id) : 'api/memos', {
          method: id ? 'PUT' : 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        if (!response.ok) {
          const error = await response.json().catch(() => ({}));
          throw new Error(error.error || '保存失败，请检查提醒时间后重试。');
        }
        memoModal.value = false;
        await loadMemos();
      } catch (error) {
        memoSaveError.value = error.message || '暂时没能保存，文字还在，请稍后重试。';
        nextTick(() => document.querySelector('.entry-editor-error')?.scrollIntoView({ block: 'nearest' }));
      } finally {
        memoSaving.value = false;
      }
    }

    async function delMemo(id) {
      if (!confirm('确定删除这条备忘录吗？')) return;
      await fetch('api/memos/' + encodeURIComponent(id), { method: 'DELETE' });
      loadMemos();
    }

    async function togglePin(id) {
      await fetch('api/memos/' + encodeURIComponent(id), { method: 'PATCH' });
      loadMemos();
    }

    function toggleDone(id, done) {
      return patchMemoState(id, { done });
    }

    function togglePaused(id, paused) {
      return patchMemoState(id, { paused });
    }

    async function patchMemoState(id, state) {
      if (memoStateBusy.value) return;
      memoStateBusy.value = true;
      memoStateError.value = '';
      try {
        const response = await fetch('api/memos/' + encodeURIComponent(id), {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(state),
        });
        if (!response.ok) throw new Error('状态保存失败，请重试');
        await loadMemos();
      } catch (error) {
        memoStateError.value = error.message || '暂时连接不上，请重试';
      } finally {
        memoStateBusy.value = false;
      }
    }

    const memoWorkspace = window.createMemoWorkspace({
      ref, computed, nextTick, memos,
      topicOptions: memoTopicOptions,
      topicStatus: memoTopicStatus,
      loadTopics: loadMemoTopics,
      refreshTimeline: () => {},
    });

    loadMemos();
    loadMemoTopics();

    return {
      memos, memoCat, filteredMemos, undoneMemos, doneMemos, showDone,
      memoModal, memoEdit, memoForm, memoTitleInp, memoSaving, memoSaveError,
      memoStateError, memoStateBusy, memoTopicOptions, memoTopicStatus,
      loadMemos, loadMemoTopics, switchCategory, goCalendar, recurrenceText,
      openMemoModal, closeMemoModal, saveMemo, delMemo, togglePin, toggleDone, togglePaused,
      ...memoWorkspace,
    };
  },
}).mount('#app');
