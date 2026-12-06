window.TopicTreePicker = {
  props: {
    nodes: {type: Array, default: () => []},
    modelValue: {type: String, default: ''},
    disabled: {type: Boolean, default: false},
    emptyLabel: {type: String, default: 'No related topic'},
    emptyHint: {type: String, default: 'Keep this item outside the topic timeline'},
    ariaLabel: {type: String, default: 'Choose a topic'},
  },
  emits: ['update:modelValue', 'change'],
  data() {
    return {
      open: false,
      expandedIds: [],
    };
  },
  computed: {
    selectedNode() {
      return this.nodes.find(node => node.topic_id === this.modelValue) || null;
    },
    selectedPath() {
      return this.selectedNode ? this.path(this.selectedNode) : this.emptyLabel;
    },
    visibleNodes() {
      return this.nodes.filter(node => {
        if (!node.parent_id) return true;
        const ancestors = (node.path || []).slice(0, -1);
        return ancestors.every(ancestor => this.expandedIds.includes(ancestor.topic_id));
      });
    },
  },
  watch: {
    modelValue: {
      immediate: true,
      handler() {
        this.revealSelection();
      },
    },
    nodes() {
      this.revealSelection();
    },
  },
  mounted() {
    document.addEventListener('pointerdown', this.handleOutsidePointer);
    document.addEventListener('keydown', this.handleDocumentKeydown);
  },
  beforeUnmount() {
    document.removeEventListener('pointerdown', this.handleOutsidePointer);
    document.removeEventListener('keydown', this.handleDocumentKeydown);
  },
  methods: {
    path(node) {
      return (node.path || []).map(part => part.title).join(' / ') || node.title || '';
    },
    depth(node) {
      if (Number.isInteger(node.depth)) return Math.max(0, node.depth);
      return Math.max(0, (node.path || []).length - 1);
    },
    hasChildren(node) {
      return this.nodes.some(candidate => candidate.parent_id === node.topic_id);
    },
    isExpanded(node) {
      return this.expandedIds.includes(node.topic_id);
    },
    revealSelection() {
      if (!this.selectedNode) return;
      const ancestorIds = (this.selectedNode.path || [])
        .slice(0, -1)
        .map(ancestor => ancestor.topic_id);
      this.expandedIds = [...new Set([...this.expandedIds, ...ancestorIds])];
    },
    toggleOpen() {
      if (this.disabled) return;
      this.open = !this.open;
      if (this.open) this.revealSelection();
    },
    toggleBranch(node) {
      if (this.isExpanded(node)) {
        const collapsedIds = new Set(
          this.nodes
            .filter(candidate => (candidate.path || []).some(part => part.topic_id === node.topic_id))
            .map(candidate => candidate.topic_id),
        );
        this.expandedIds = this.expandedIds.filter(topicId => !collapsedIds.has(topicId));
      } else {
        this.expandedIds = [...this.expandedIds, node.topic_id];
      }
    },
    choose(topicId) {
      this.$emit('update:modelValue', topicId);
      this.$emit('change', topicId);
      this.open = false;
    },
    handleOutsidePointer(event) {
      if (this.open && !this.$el.contains(event.target)) this.open = false;
    },
    handleDocumentKeydown(event) {
      if (this.open && event.key === 'Escape') {
        this.open = false;
        this.$refs.trigger?.focus();
      }
    },
  },
  template: `
    <div class="topic-tree-picker" :class="{open,disabled}">
      <button ref="trigger" type="button" class="topic-tree-trigger" :disabled="disabled" :aria-label="ariaLabel" :aria-expanded="open" aria-haspopup="tree" @click="toggleOpen">
        <span class="topic-tree-trigger-copy">
          <small>{{ modelValue ? 'SELECTED TOPIC' : 'TOPIC' }}</small>
          <strong>{{ selectedPath }}</strong>
        </span>
        <span class="topic-tree-trigger-mark" aria-hidden="true">{{ open ? '⌃' : '⌄' }}</span>
      </button>
      <section v-if="open" class="topic-tree-panel" role="tree" :aria-label="ariaLabel">
        <header><span>Browse topics</span><small>Expand one level at a time</small></header>
        <div class="topic-tree-list">
          <div class="topic-tree-row topic-tree-empty-row" :class="{selected:!modelValue}" role="treeitem" aria-level="1">
            <span class="topic-tree-branch-spacer" aria-hidden="true"></span>
            <button type="button" class="topic-tree-name" @click="choose('')"><span>{{ emptyLabel }}</span><small>{{ emptyHint }}</small></button>
          </div>
          <div v-for="node in visibleNodes" :key="node.topic_id" class="topic-tree-row" :class="{selected:modelValue===node.topic_id}" :style="{'--topic-picker-depth':Math.min(depth(node),6)}" role="treeitem" :aria-level="depth(node)+1" :aria-expanded="hasChildren(node)?isExpanded(node):undefined">
            <button v-if="hasChildren(node)" type="button" class="topic-tree-branch" :aria-label="(isExpanded(node)?'Collapse ':'Expand ')+path(node)" @click.stop="toggleBranch(node)">{{ isExpanded(node) ? '−' : '+' }}</button>
            <span v-else class="topic-tree-branch-spacer" aria-hidden="true"></span>
            <button type="button" class="topic-tree-name" @click="choose(node.topic_id)"><span>{{ node.title }}</span><small v-if="modelValue===node.topic_id">{{ path(node) }}</small><small v-else-if="hasChildren(node)">Contains subtopics</small></button>
            <span v-if="modelValue===node.topic_id" class="topic-tree-check" aria-hidden="true">✓</span>
          </div>
          <p v-if="!nodes.length" class="topic-tree-empty">No topics are available.</p>
        </div>
      </section>
    </div>
  `,
};
