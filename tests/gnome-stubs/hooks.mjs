// Resolves the GNOME Shell imports to the stubs of this folder.
export async function resolve(specifier, context, next) {
    if (specifier.startsWith('gi://') || specifier.startsWith('resource://'))
        return { url: new URL('./stubs.mjs?' + specifier, import.meta.url).href, format: 'module', shortCircuit: true };
    const resolved = await next(specifier, context);
    // GJS always loads modules; without package.json Node.js would assume CommonJS
    return resolved.url.includes('/gnome-extension/') ? { ...resolved, format: 'module' } : resolved;
}
