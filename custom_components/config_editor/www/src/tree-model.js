export function createTreeNode(name = "", path = "") {
  return { name, path, children: new Map(), file: null, directory: null };
}

export function buildTree({ directories = [], files = [] } = {}) {
  const root = createTreeNode();
  for (const directory of directories || []) {
    const parts = directory.path.split("/");
    let node = root;
    let currentPath = "";
    for (const part of parts) {
      currentPath = currentPath ? `${currentPath}/${part}` : part;
      if (!node.children.has(part)) {
        node.children.set(part, createTreeNode(part, currentPath));
      }
      node = node.children.get(part);
    }
    node.directory = directory;
  }
  for (const file of files || []) {
    const parts = file.path.split("/");
    let node = root;
    let currentPath = "";
    for (const part of parts) {
      currentPath = currentPath ? `${currentPath}/${part}` : part;
      if (!node.children.has(part)) {
        node.children.set(part, createTreeNode(part, currentPath));
      }
      node = node.children.get(part);
    }
    node.file = file;
  }
  return root;
}

export function isFolder(node) {
  return Boolean(node?.directory || (node?.children?.size > 0 && !node?.file));
}

export function sortedNodes(children) {
  return [...children.values()].sort((a, b) => {
    const aFolder = isFolder(a);
    const bFolder = isFolder(b);
    if (aFolder !== bFolder) return aFolder ? -1 : 1;
    return a.name.localeCompare(b.name);
  });
}
