// Interactive roadmap. Server data is the source of truth; every status change is saved by the server.
// Structure per node: <g.node-slot translate> > <g.node-fade> > <g.node.float (events)>.
(function () {
  var root = document.getElementById('roadmap');
  var dataEl = document.getElementById('roadmap-data');
  var panel = document.getElementById('roadmap-panel');
  var progressEl = document.getElementById('roadmap-progress');
  if (!root || !dataEl || !panel) return;

  var SVG_NS = 'http://www.w3.org/2000/svg';
  var COL = 226, ROW = 74, NODE_W = 200, NODE_H = 50, PAD = 20;
  var STATUS_LABEL = { completed: 'Completed', ongoing: 'Ongoing', upcoming: 'Upcoming' };
  var csrf = root.getAttribute('data-csrf');
  var dataUrl = root.getAttribute('data-data-url');
  var topicsBase = root.getAttribute('data-topics-base');

  var tree = JSON.parse(dataEl.textContent);
  var index = {};
  var expanded = {};
  var selectedId = null;
  var seenNodes = {};
  var seenEdges = {};
  var firstRender = true;
  var changedId = null;

  function indexNodes(nodes) {
    nodes.forEach(function (node) {
      index[node.id] = node;
      indexNodes(node.children);
    });
  }
  function setTree(newTree) {
    tree = newTree;
    index = {};
    indexNodes(tree.roots);
  }
  function countCompleted() {
    return Object.keys(index).filter(function (id) { return index[id].status === 'completed'; }).length;
  }

  // Leaves take successive rows; parents centre over their visible children.
  function layout() {
    var items = [];
    var edges = [];
    var cursor = 0;
    var maxDepth = 0;

    function place(node, depth) {
      var item = { node: node, depth: depth, y: 0 };
      items.push(item);
      maxDepth = Math.max(maxDepth, depth);
      var visibleKids = expanded[node.id] ? node.children : [];
      if (!visibleKids.length) {
        item.y = cursor;
        cursor += 1;
      } else {
        var kidItems = visibleKids.map(function (kid) {
          var kidItem = place(kid, depth + 1);
          edges.push({ from: item, to: kidItem });
          return kidItem;
        });
        item.y = (kidItems[0].y + kidItems[kidItems.length - 1].y) / 2;
      }
      return item;
    }

    var courseNode = { id: 'course', title: tree.course.name, children: tree.roots, status: '' };
    var courseItem = { node: courseNode, depth: 0, y: 0 };
    items.push(courseItem);
    var rootItems = tree.roots.map(function (rootNode) {
      var rootItem = place(rootNode, 1);
      edges.push({ from: courseItem, to: rootItem });
      return rootItem;
    });
    if (rootItems.length) courseItem.y = (rootItems[0].y + rootItems[rootItems.length - 1].y) / 2;
    return { items: items, edges: edges, rows: Math.max(cursor, 1), maxDepth: maxDepth };
  }

  function el(name, attrs, text) {
    var node = document.createElementNS(SVG_NS, name);
    Object.keys(attrs || {}).forEach(function (key) { node.setAttribute(key, attrs[key]); });
    if (text !== undefined) node.textContent = text;
    return node;
  }
  function truncate(text, max) {
    return text.length > max ? text.slice(0, max - 1) + '…' : text;
  }

  function render() {
    var lay = layout();
    var width = PAD * 2 + lay.maxDepth * COL + NODE_W;
    var height = PAD * 2 + lay.rows * ROW;
    var svg = el('svg', {
      viewBox: '0 0 ' + width + ' ' + height,
      width: width, height: height,
      role: 'img', 'aria-label': tree.course.name + ' topic graph'
    });
    var entrance = 0;

    lay.edges.forEach(function (edge) {
      var x1 = PAD + edge.from.depth * COL + NODE_W;
      var y1 = PAD + edge.from.y * ROW + NODE_H / 2;
      var x2 = PAD + edge.to.depth * COL;
      var y2 = PAD + edge.to.y * ROW + NODE_H / 2;
      var mid = (x1 + x2) / 2;
      var key = edge.from.node.id + '>' + edge.to.node.id;
      var path = el('path', {
        d: 'M' + x1 + ' ' + y1 + ' C' + mid + ' ' + y1 + ' ' + mid + ' ' + y2 + ' ' + x2 + ' ' + y2,
        class: 'edge', pathLength: 1
      });
      if (!seenEdges[key]) {
        seenEdges[key] = true;
        if (!firstRender) {
          path.setAttribute('class', 'edge is-new');
          path.style.setProperty('--len', '1');
          path.style.animationDelay = (entrance * 60) + 'ms';
          entrance += 1;
        }
      }
      svg.appendChild(path);
    });

    lay.items.forEach(function (item, position) {
      var node = item.node;
      var isCourse = node.id === 'course';
      var x = PAD + item.depth * COL;
      var y = PAD + item.y * ROW;
      var slot = el('g', { transform: 'translate(' + x + ',' + y + ')' });
      var fade = el('g', { class: 'node-fade' });
      var state = isCourse ? 'course-node' : (node.status || 'upcoming');
      var classes = 'node float ' + state + (node.suggested ? ' suggested' : '') + (node.id === selectedId ? ' selected' : '');
      var group = el('g', {
        class: classes,
        tabindex: 0, role: 'button',
        'aria-label': node.title + (isCourse ? '' : ', ' + (STATUS_LABEL[node.status] || 'Upcoming')
          + (node.suggested ? ', completion suggested' : '')),
        'data-id': node.id
      });
      group.style.animationDelay = ((position % 5) * 0.7) + 's';

      group.appendChild(el('rect', { x: 0, y: 0, width: NODE_W, height: NODE_H, rx: 12, ry: 12 }));
      group.appendChild(el('text', { x: 14, y: NODE_H / 2 + 5, class: 'node-label' }, truncate(node.title, 23)));
      if (!isCourse && node.status === 'completed') {
        group.appendChild(el('text', { x: NODE_W - 22, y: NODE_H / 2 + 5, class: 'node-mark' }, '✓'));
      }
      if (!isCourse && node.children.length) {
        group.appendChild(el('text', { x: NODE_W - 22, y: NODE_H / 2 + 5, class: 'node-mark' },
          expanded[node.id] ? '–' : '+'));
      }
      if (node.suggested) {
        group.appendChild(el('circle', { cx: NODE_W - 6, cy: 6, r: 4.5, class: 'suggest-dot' }));
      }

      // Mouse clicks must not move focus, because focusing a partly visible node scrolls the canvas.
      group.addEventListener('mousedown', function (event) { event.preventDefault(); });
      group.addEventListener('click', function () { onNodeClick(node); });
      group.addEventListener('keydown', function (event) {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          onNodeClick(node);
        }
      });

      // Entrance animation only plays the first time a node appears, not on every re-render.
      if (!seenNodes[node.id]) {
        seenNodes[node.id] = true;
        if (!firstRender) {
          fade.setAttribute('class', 'node-fade is-new');
          fade.style.animationDelay = (entrance * 60) + 'ms';
          entrance += 1;
        }
      }
      if (changedId !== null && node.id === changedId) group.classList.add('changed');
      fade.appendChild(group);
      slot.appendChild(fade);
      svg.appendChild(slot);
    });

    // Keep the reader's place on the canvas across re-renders.
    var scrollX = root.scrollLeft, scrollY = root.scrollTop;
    root.innerHTML = '';
    root.appendChild(svg);
    firstRender = false;
    changedId = null;
    root.scrollLeft = scrollX;
    root.scrollTop = scrollY;
    renderPanel();
    progressEl.textContent = countCompleted() + ' of ' + Object.keys(index).length + ' topics completed';
  }

  function onNodeClick(node) {
    if (node.id !== 'course' && node.children.length) {
      expanded[node.id] = !expanded[node.id];
    }
    selectedId = node.id;
    render();
  }

  function renderPanel() {
    var node = index[selectedId];
    panel.innerHTML = '';
    if (!node) {
      var hint = document.createElement('p');
      hint.className = 'muted';
      hint.textContent = 'Select a topic to see its details.';
      panel.appendChild(hint);
      return;
    }
    var title = document.createElement('h2');
    title.textContent = node.title;
    panel.appendChild(title);

    if (node.description) {
      var desc = document.createElement('p');
      desc.className = 'muted small';
      desc.textContent = node.description;
      panel.appendChild(desc);
    }
    if (node.checkpoint) {
      var cp = document.createElement('p');
      cp.className = 'small muted';
      cp.textContent = 'Linked to: ' + node.checkpoint + ' assessment';
      panel.appendChild(cp);
    }
    var current = document.createElement('p');
    current.className = 'status-line';
    current.textContent = 'Status: ' + (STATUS_LABEL[node.status] || 'Upcoming');
    panel.appendChild(current);

    if (node.suggested) {
      var box = document.createElement('div');
      box.className = 'suggestion';
      var text = document.createElement('p');
      text.textContent = 'Suggested: mark as completed. ' + (node.reason || '');
      box.appendChild(text);
      var actions = document.createElement('div');
      actions.className = 'actions';
      actions.appendChild(actionButton('Accept', function () { suggestionAction('accept'); }, 'btn btn--primary btn--sm'));
      actions.appendChild(actionButton('Dismiss', function () { suggestionAction('dismiss'); }, 'btn btn--secondary btn--sm'));
      box.appendChild(actions);
      panel.appendChild(box);
    }

    var group = document.createElement('div');
    group.className = 'status-actions';
    ['completed', 'ongoing', 'upcoming'].forEach(function (state) {
      var button = actionButton(STATUS_LABEL[state], function () { setStatus(state); }, 'status-option');
      button.setAttribute('aria-pressed', String(node.status === state));
      group.appendChild(button);
    });
    panel.appendChild(group);
  }

  function actionButton(label, handler, className) {
    var button = document.createElement('button');
    button.type = 'button';
    button.className = className;
    button.textContent = label;
    button.addEventListener('click', handler);
    return button;
  }

  function post(url, body) {
    return fetch(url, {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'X-CSRFToken': csrf, 'Content-Type': 'application/x-www-form-urlencoded' },
      body: new URLSearchParams(body).toString()
    }).then(function (response) {
      if (!response.ok) throw new Error('Request failed (' + response.status + ')');
      return response.json();
    });
  }
  function refresh() {
    return fetch(dataUrl, { credentials: 'same-origin' })
      .then(function (response) { return response.json(); })
      .then(function (fresh) { setTree(fresh); render(); });
  }
  function setStatus(state) {
    var id = selectedId;
    post(topicsBase + id + '/status/', { status: state }).then(function () { changedId = id; return refresh(); }).catch(showError);
  }
  function suggestionAction(action) {
    var id = selectedId;
    post(topicsBase + id + '/suggestion/', { action: action }).then(function () { changedId = id; return refresh(); }).catch(showError);
  }
  function showError(error) {
    var note = document.createElement('p');
    note.className = 'error';
    note.setAttribute('role', 'alert');
    note.textContent = 'That change could not be saved. Please try again. (' + error.message + ')';
    panel.appendChild(note);
  }

  setTree(tree);
  render();
})();
