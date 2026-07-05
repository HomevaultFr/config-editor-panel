import assert from "node:assert/strict";

const registry = new Map();
globalThis.HTMLElement = class {};
globalThis.customElements = {
  get: (name) => registry.get(name),
  define: (name, klass) => registry.set(name, klass),
};
globalThis.document = {
  createElement(tagName) {
    return {
      tagName: tagName.toUpperCase(),
      children: [],
      className: "",
      style: {},
      append(...children) {
        this.children.push(...children);
      },
      addEventListener() {},
      setAttribute(name, value) {
        this[name] = value;
      },
    };
  },
};

const { translate } = await import("../custom_components/config_editor/www/src/i18n.js");
const { buildTree, isFolder, sortedNodes } =
  await import("../custom_components/config_editor/www/src/tree-model.js");
const { createConfigEditorApi } =
  await import("../custom_components/config_editor/www/src/api-client.js");
const { formatBackupMeta } =
  await import("../custom_components/config_editor/www/src/backup-panel.js");
const { callSystemAction } =
  await import("../custom_components/config_editor/www/src/system-actions.js");
await import("../custom_components/config_editor/www/src/file-tree.js");
await import("../custom_components/config_editor/www/src/editor-host.js");

function testTranslationFallbackAndInterpolation() {
  assert.equal(
    translate("en", "saved_path", { path: "configuration.yaml" }),
    "Saved configuration.yaml",
  );
  assert.equal(
    translate("fr-FR", "read_only_filesystem"),
    "/config est en lecture seule. L'editeur peut parcourir les fichiers, mais ne peut pas enregistrer.",
  );
  assert.equal(translate("unknown", "loaded"), "Loaded");
}

function testTreeModelSortsFoldersBeforeFilesAndBuildsNestedNodes() {
  const tree = buildTree({
    directories: [
      { path: "z_folder", version: "1" },
      { path: "a_folder", version: "2" },
    ],
    files: [{ path: "configuration.yaml" }, { path: "a_folder/nested.yaml" }],
  });
  const nodes = sortedNodes(tree.children);
  assert.deepEqual(
    nodes.map((node) => [node.name, isFolder(node)]),
    [
      ["a_folder", true],
      ["z_folder", true],
      ["configuration.yaml", false],
    ],
  );
  assert.equal(
    tree.children.get("a_folder").children.get("nested.yaml").file.path,
    "a_folder/nested.yaml",
  );
}

function testCustomElementsAreRegistered() {
  assert.equal(typeof registry.get("config-editor-file-tree"), "function");
  assert.equal(typeof registry.get("config-editor-editor-host"), "function");
}

async function testApiClientNormalizesBackendErrors() {
  const api = createConfigEditorApi({
    async fetchWithAuth() {
      return {
        ok: false,
        status: 409,
        statusText: "Conflict",
        async json() {
          return { message: "changed", code: "conflict" };
        },
      };
    },
  });

  await assert.rejects(api("file/update"), (err) => {
    assert.equal(err.message, "changed");
    assert.equal(err.status, 409);
    assert.equal(err.code, "conflict");
    return true;
  });
}

function testBackupMetaFormatsAvailableFields() {
  assert.equal(formatBackupMeta({ size: 42 }), "42 B");
}

async function testSystemActionCallsHomeAssistantService() {
  const calls = [];
  await callSystemAction(
    {
      callService(domain, service) {
        calls.push([domain, service]);
        return Promise.resolve();
      },
    },
    "reload_all",
  );

  assert.deepEqual(calls, [["homeassistant", "reload_all"]]);
}

testTranslationFallbackAndInterpolation();
testTreeModelSortsFoldersBeforeFilesAndBuildsNestedNodes();
testCustomElementsAreRegistered();
await testApiClientNormalizesBackendErrors();
testBackupMetaFormatsAvailableFields();
await testSystemActionCallsHomeAssistantService();
