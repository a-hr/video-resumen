const isApple = /mac|iphone|ipad/i.test(navigator.userAgent);

export const UNDO_KEYS = isApple ? "⌘Z" : "Ctrl+Z";
export const REDO_KEYS = isApple ? "⇧⌘Z" : "Ctrl+Y";
