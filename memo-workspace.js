/* Memo-to-topic linking reuses the existing memo PUT and live topic catalog. */
window.createMemoWorkspace = function ({ref, computed, nextTick, memos, topicOptions, topicStatus, loadTopics, refreshTimeline}) {
  const memoLinkMode = ref(false);
  const memoLinkSelectedId = ref('');
  const memoLinkBusy = ref(false);
  const memoLinkError = ref('');
  const memoLinkNotice = ref('');
  const memoLinkSearch = ref('');
  const memoLinkExpanded = ref([]);
  const memoLinkTargetId = ref('');
  const memoLinkCurve = ref('');
  const memoLinkSelected = computed(() => memos.value.find(memo => memo.id === memoLinkSelectedId.value));
  const memoLinkNodes = computed(() => {
    const query = memoLinkSearch.value.trim().toLocaleLowerCase();
    return topicOptions.value.filter(node => {
      const path = (node.path || []).map(part => part.title).join(' / ');
      if (query) return (path || node.title || '').toLocaleLowerCase().includes(query);
      return (node.path || []).slice(0, -1).every(parent => memoLinkExpanded.value.includes(parent.topic_id));
    });
  });
  function memoTopicLabel(memo) {
    const topic = topicOptions.value.find(node => node.topic_id === memo.topic_id);
    return topic ? (topic.path || []).map(part => part.title).join(' / ') || topic.title : memo.topic_path || '';
  }
  function memoTopicHasChildren(node) {
    return topicOptions.value.some(topic => topic.parent_id === node.topic_id);
  }
  function toggleMemoTopic(node) {
    const id = node.topic_id;
    memoLinkExpanded.value = memoLinkExpanded.value.includes(id)
      ? memoLinkExpanded.value.filter(value => value !== id)
      : [...memoLinkExpanded.value, id];
    memoLinkCurve.value = '';
  }
  async function toggleMemoLinkMode() {
    if (memoLinkBusy.value) return;
    memoLinkMode.value = !memoLinkMode.value;
    memoLinkError.value = '';
    memoLinkNotice.value = '';
    memoLinkCurve.value = '';
    if (memoLinkMode.value) await loadTopics();
  }
  function selectMemoLink(memo) {
    if (!memoLinkMode.value || memoLinkBusy.value) return;
    memoLinkSelectedId.value = memo.id;
    memoLinkTargetId.value = '';
    memoLinkCurve.value = '';
    memoLinkError.value = '';
    memoLinkNotice.value = '';
  }
  function refreshMemoLinkCurve() {
    const workspace = document.querySelector('.memo-workspace');
    if (!workspace || !memoLinkTargetId.value) return;
    const selected = workspace.querySelector('.memo-card.is-link-selected');
    const target = [...workspace.querySelectorAll('[data-link-topic]')]
      .find(node => node.dataset.linkTopic === memoLinkTargetId.value);
    if (!selected || !target) {
      memoLinkCurve.value = '';
      return;
    }
    const root = workspace.getBoundingClientRect();
    const left = selected.getBoundingClientRect();
    const right = target.getBoundingClientRect();
    const x1 = left.right - root.left;
    const y1 = left.top + Math.min(left.height / 2, 32) - root.top;
    const x2 = right.left - root.left;
    const y2 = right.top + right.height / 2 - root.top;
    const middle = (x1 + x2) / 2;
    memoLinkCurve.value = `M ${x1} ${y1} C ${middle} ${y1}, ${middle} ${y2}, ${x2} ${y2}`;
  }
  async function linkMemoTopic(node) {
    const memo = memoLinkSelected.value;
    if (!memo || memoLinkBusy.value || topicStatus.value !== 'current') return;
    memoLinkBusy.value = true;
    memoLinkError.value = '';
    memoLinkNotice.value = '';
    try {
      const response = await fetch('api/memos/' + encodeURIComponent(memo.id), {
        method: 'PUT',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({topic_id: node ? node.topic_id : ''}),
      });
      const payload = await response.json();
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'Could not save this link.');
      // A background reminder refresh may replace the list while this save is pending.
      const current = memos.value.find(item => item.id === memo.id);
      if (current) {
        Object.assign(current, payload.memo);
        current.topic_id = node ? node.topic_id : '';
        current.topic_path = node ? (node.path || []).map(part => part.title).join(' / ') : '';
      }
      memoLinkTargetId.value = node ? node.topic_id : '';
      memoLinkNotice.value = node ? 'Linked. Pick another note to keep going.' : 'Link removed.';
      await nextTick();
      // The directory slides in with a .4-.55s transition; measuring the target
      // mid-transition puts the line on the wrong edge. Wait for it to settle.
      const workspace = document.querySelector('.memo-workspace');
      if (workspace) {
        await new Promise(resolve => {
          let settled = false;
          const finish = () => {
            if (settled) return;
            settled = true;
            workspace.removeEventListener('transitionend', finish);
            resolve();
          };
          workspace.addEventListener('transitionend', finish, { once: true });
          setTimeout(finish, 650);
        });
      }
      refreshMemoLinkCurve();
      refreshTimeline();
    } catch (error) {
      memoLinkError.value = error.message || 'Could not save this link. Please try again.';
    } finally {
      memoLinkBusy.value = false;
    }
  }
  return {
    memoLinkMode, memoLinkSelectedId, memoLinkSelected, memoLinkBusy, memoLinkError,
    memoLinkNotice, memoLinkSearch, memoLinkExpanded, memoLinkTargetId, memoLinkCurve,
    memoLinkNodes, memoTopicLabel, memoTopicHasChildren, toggleMemoTopic,
    toggleMemoLinkMode, selectMemoLink, linkMemoTopic, refreshMemoLinkCurve,
  };
};
