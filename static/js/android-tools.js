(function () {
    'use strict';

    const root = document.documentElement;
const androidUser = document.getElementById('techcenter-android-user');

const currentRole = androidUser?.dataset.role || '';
const currentSchool = androidUser?.dataset.schoolId || '';


const toolbar = document.getElementById('android-display-toolbar');
const hasInbox = !!toolbar &&
    !!document.getElementById('android-notification-button');

const GUEST_NOTIFICATION_KEY = 'tc_android_notification_history_guest';

let inboxAddNotification = null;
const pendingInboxNotifications = [];

function saveGuestNotification(data) {
    if (!data) return;

    try {
        const items = JSON.parse(
            localStorage.getItem(GUEST_NOTIFICATION_KEY) || '[]'
        );

        const title = String(data.title || 'TECHCENTER Notification');
        const message = String(data.message || data.body || '');

        if (!message && !title) return;

        const sourceId = data.id || data.notification_id || '';

        if (
            sourceId &&
            items.some(item => item.sourceId === String(sourceId))
        ) {
            return;
        }

        items.unshift({
            id: 'tc_guest_' + Date.now() + '_' + Math.random().toString(36).slice(2, 8),
            sourceId: sourceId ? String(sourceId) : '',
            title: title,
            message: message,
            date: data.date || data.timestamp || new Date().toISOString(),
            type: data.type || 'announcement',
            url: data.url || '',
            read: false
        });

        localStorage.setItem(
            GUEST_NOTIFICATION_KEY,
            JSON.stringify(items.slice(0, 200))
        );

    } catch (error) {
        console.error('Could not save guest notification:', error);
    }
}


function showGuestPushPopup(data) {
    if (localStorage.getItem('tc_guest_popup_alerts_enabled') === 'false') {
        return;
    }

    let popup = document.getElementById('tc-guest-push-popup');

    if (!popup) {
        popup = document.createElement('section');
        popup.id = 'tc-guest-push-popup';
        popup.setAttribute('role', 'alertdialog');
        popup.setAttribute('aria-live', 'polite');

        popup.style.cssText = `
            position:fixed;
            top:max(18px,env(safe-area-inset-top));
            left:12px;
            right:12px;
            z-index:2147483647;
            overflow:hidden;
            border-radius:22px;
            background:#fff;
            color:#0f2341;
            box-shadow:0 14px 42px rgba(2,12,30,.32);
            font-family:Arial,sans-serif;
        `;

        const header = document.createElement('div');
        header.style.cssText = `
            display:flex;
            align-items:center;
            gap:14px;
            padding:18px 20px;
            color:#fff;
            background:linear-gradient(110deg,#005bbb,#692dbe,#e16923);
        `;

        const icon = document.createElement('span');
        icon.textContent = '🔔';
        icon.style.fontSize = '28px';

        const brand = document.createElement('div');

        const brandTitle = document.createElement('strong');
        brandTitle.textContent = 'TECHCENTER SCHOOL PORTAL';
        brandTitle.style.cssText =
            'display:block;font-size:11px;letter-spacing:.7px;';

        const subtitle = document.createElement('div');
        subtitle.textContent = 'You have a new notification';
        subtitle.style.cssText = 'font-size:13px;margin-top:5px;';

        brand.append(brandTitle, subtitle);
        header.append(icon, brand);

        const content = document.createElement('div');
        content.style.cssText = 'padding:20px 22px 10px;';

        const heading = document.createElement('strong');
        heading.id = 'tc-guest-push-title';
        heading.style.cssText =
            'display:block;font-size:19px;line-height:1.4;color:#0f2341;';

        const message = document.createElement('div');
        message.id = 'tc-guest-push-message';
        message.style.cssText = `
            font-size:14px;
            line-height:1.65;
            color:#415066;
            white-space:pre-wrap;
            overflow-wrap:anywhere;
            margin-top:10px;
            max-height:42vh;
            overflow:auto;
        `;

        content.append(heading, message);

        const footer = document.createElement('div');
        footer.style.cssText = `
            display:flex;
            align-items:center;
            justify-content:space-between;
            gap:10px;
            padding:10px 20px 20px;
        `;

        const toggle = document.createElement('button');
        toggle.type = 'button';
        toggle.id = 'tc-guest-alert-toggle';

        toggle.style.cssText = `
            border:1px solid #d7e0ed;
            border-radius:10px;
            padding:9px 11px;
            background:#f4f7fb;
            color:#24364d;
            font-size:11px;
            font-weight:700;
        `;

        const close = document.createElement('button');
        close.type = 'button';
        close.textContent = 'GOT IT';

        close.style.cssText = `
            min-width:110px;
            min-height:46px;
            border:0;
            border-radius:12px;
            padding:10px 20px;
            background:linear-gradient(110deg,#005bbb,#4b41be);
            color:#fff;
            font-size:13px;
            font-weight:800;
            letter-spacing:.5px;
        `;

        toggle.addEventListener('click', function (event) {
            event.preventDefault();
            event.stopPropagation();

            const enabled =
                localStorage.getItem('tc_guest_popup_alerts_enabled') !== 'false';

            localStorage.setItem(
                'tc_guest_popup_alerts_enabled',
                String(!enabled)
            );

            updateGuestAlertToggle();
        });

        close.addEventListener('click', function () {
            popup.remove();
        });

        footer.append(toggle, close);
        popup.append(header, content, footer);

        document.body.appendChild(popup);
    }

    document.getElementById('tc-guest-push-title').textContent =
        data.title || data.subject || 'TECHCENTER Notification';

    document.getElementById('tc-guest-push-message').textContent =
        data.message || data.body || data.text || '';

    updateGuestAlertToggle();
}

function updateGuestAlertToggle() {
    const toggle = document.getElementById('tc-guest-alert-toggle');

    if (!toggle) return;

    const enabled =
        localStorage.getItem('tc_guest_popup_alerts_enabled') !== 'false';

    toggle.textContent = enabled
        ? 'Pop-up alerts: ON'
        : 'Pop-up alerts: OFF';
}



function receiveTechcenterNotification(data) {
    if (!data || typeof data !== 'object') return;

    // Normalise the notification received from Android/Firebase.
    const notification = {
        ...data,
        title: data.title || data.subject || 'TECHCENTER Notification',
        message: data.message || data.body || data.text || '',
        date: data.date || data.timestamp || new Date().toISOString(),
        type: data.type || 'announcement',
        url: data.url || ''
    };

    if (hasInbox) {
        // Authenticated user: save to the central Alerts inbox.
        if (inboxAddNotification) {
            handleTechcenterNotification(notification);
        } else {
            pendingInboxNotifications.push(notification);
        }
    } else {
        // Login/guest page: save until the user logs in.
        saveGuestNotification(notification);

        // Show the popup only when guest pop-ups are enabled.
        showGuestPushPopup(notification);
    }
}


// Make the notification receiver available immediately,
// including on the login page.
window.__tcReceiveNotification = receiveTechcenterNotification;
window.__tcNotificationReceiverReady = true;

// MainActivity dispatches this event when Firebase delivers a push while
// the WebView is open. Listen to the exact event emitted by the existing app.
window.addEventListener('techcenter:notification', function (event) {
    const payload = event && event.detail;
    if (payload) receiveTechcenterNotification(payload);
});

// Restore notifications received before android-tools.js loaded.
const PENDING_PUSH_KEY = 'tc_android_pending_push_notifications';

let earlyNotifications = [];

try {
    const stored = JSON.parse(
        localStorage.getItem(PENDING_PUSH_KEY) || '[]'
    );

    if (Array.isArray(stored)) {
        earlyNotifications = stored;
    }
} catch (error) {
    console.error('Unable to restore pending notifications:', error);
}

// Process the queued notifications.
// On the login page, save them and display the guest popup.
// On authenticated pages, queue them until the inbox is ready.
earlyNotifications.forEach(receiveTechcenterNotification);

// Clear the persistent queue after processing.
if (earlyNotifications.length) {
    localStorage.removeItem(PENDING_PUSH_KEY);
}

// Allow the notification receiver to register before
// checking whether the Android interface is available.
if (!root.classList.contains('techcenter-android-app')) return;

// Login pages have no authenticated toolbar.
if (!toolbar) return;

/* ======================================
   DARK MODE
====================================== */

const darkButton = document.getElementById('android-dark-toggle');
const darkIcon = document.getElementById('android-dark-icon');
const darkLabel = document.getElementById('android-dark-label');

let isDark = localStorage.getItem('tc_android_dark_mode') === 'true';

function applyDarkMode() {
    root.classList.toggle('tc-dark', isDark);

    if (darkIcon) {
        darkIcon.textContent = isDark ? '☀️' : '🌙';
    }

    if (darkLabel) {
        darkLabel.textContent = isDark ? 'Light' : 'Dark';
    }

    localStorage.setItem('tc_android_dark_mode', String(isDark));
}

if (darkButton) {
    darkButton.addEventListener('click', function () {
        isDark = !isDark;
        applyDarkMode();
    });
}

applyDarkMode();

/* ======================================
   PAGE ZOOM: 80% TO 150%
====================================== */

const zoomContent =
    document.getElementById('android-zoom-content');

const isLoginPage = document.body.classList.contains('login-layout');
const zoomIn = document.getElementById('android-zoom-in');
const zoomOut = document.getElementById('android-zoom-out');
const zoomLevel = document.getElementById('android-zoom-level');

let zoom = parseFloat(localStorage.getItem('tc_android_zoom') || '1');

if (!Number.isFinite(zoom)) zoom = 1;

function applyZoom() {
    zoom = Math.max(0.8, Math.min(1.5, zoom));

    if (zoomContent && !isLoginPage) {
        zoomContent.style.zoom = String(zoom);
    }

    if (zoomLevel) {
        zoomLevel.textContent = Math.round(zoom * 100) + '%';
    }

    localStorage.setItem('tc_android_zoom', String(zoom));
}

if (zoomIn) {
    zoomIn.addEventListener('click', function () {
        zoom = Math.round((zoom + 0.1) * 10) / 10;
        applyZoom();
    });
}

if (zoomOut) {
    zoomOut.addEventListener('click', function () {
        zoom = Math.round((zoom - 0.1) * 10) / 10;
        applyZoom();
    });
}

applyZoom();

/* ======================================
   NOTIFICATION STORAGE
====================================== */

const GUEST_STORAGE_KEY = 'tc_android_notification_history_guest';

const currentUserId = androidUser?.dataset.userId || '';

const STORAGE_KEY = (currentSchool && currentRole && currentUserId)
    ? 'tc_android_notification_history_' +
      currentSchool + '_' + currentRole + '_' + currentUserId
    : GUEST_STORAGE_KEY;

// This switch controls in-app pop-up cards only. Notifications remain saved
// in Alerts when the user switches pop-ups off.
const IN_APP_ALERTS_KEY = STORAGE_KEY + '_in_app_alerts_enabled';
let inAppAlertsEnabled = localStorage.getItem(IN_APP_ALERTS_KEY) !== 'false';

// Shared list of guest notifications migrated into this account.
const migratedNotificationIds = [];

const notificationButton = document.getElementById('android-notification-button');
const notificationCount = document.getElementById('android-notification-count');

const overlay = document.getElementById('android-notification-overlay');
const closeButton = document.getElementById('android-notification-close');

const list = document.getElementById('android-notification-list');
const empty = document.getElementById('android-notification-empty');
const summary = document.getElementById('android-notification-summary');

const markAllButton = document.getElementById('android-mark-all-read');
const clearButton = document.getElementById('android-clear-notifications');

const detail = document.getElementById('android-notification-detail');
const detailTitle = document.getElementById('android-detail-title');
const detailDate = document.getElementById('android-detail-date');
const detailMessage = document.getElementById('android-detail-message');
const detailLink = document.getElementById('android-detail-link');
const backButton = document.getElementById('android-notification-back');

function loadNotifications() {
    try {
        const data = JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]');
        return Array.isArray(data) ? data : [];
    } catch (error) {
        console.error('Unable to read notification history:', error);
        return [];
    }
}

function saveNotifications(items) {
    // Keep the latest 200 notifications.
    items = items.slice(0, 200);

    try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(items));
    } catch (error) {
        console.error('Unable to save notification history:', error);
    }
}

function migrateGuestNotifications() {

    // Migrate only after a specific user has logged in.
    if (!currentSchool || !currentRole || !currentUserId) return;

    try {
        const guestItems = JSON.parse(
            localStorage.getItem(GUEST_STORAGE_KEY) || '[]'
        );

        if (!Array.isArray(guestItems) || !guestItems.length) return;

        const currentItems = loadNotifications();

        guestItems.forEach(function (guestItem) {
            const duplicate = currentItems.some(function (item) {
    return (
        (guestItem.id && item.id === guestItem.id) ||
        (guestItem.sourceId &&
            item.sourceId === guestItem.sourceId)
    );
});

            if (duplicate) return;

            const migratedItem = {
                id: guestItem.id ||
                    'tc_migrated_' + Date.now() + '_' +
                    Math.random().toString(36).slice(2, 8),

                sourceId: guestItem.sourceId || '',
                title: guestItem.title || 'TECHCENTER Announcement',
                message: guestItem.message || '',
                date: guestItem.date || new Date().toISOString(),
                type: guestItem.type || 'announcement',
                url: guestItem.url || '',
                read: !!guestItem.read
            };

            currentItems.push(migratedItem);
            migratedNotificationIds.push(migratedItem.id);
        });

        currentItems.sort(function (a, b) {
            return new Date(b.date) - new Date(a.date);
        });

        saveNotifications(currentItems);
        localStorage.removeItem(GUEST_STORAGE_KEY);

    } catch (error) {
        console.error('Unable to migrate guest notifications:', error);
    }
}

function escapeNotificationText(value) {
    return String(value == null ? '' : value);
}

function updateNotificationCount() {
    const items = loadNotifications();
    const unread = items.filter(item => !item.read).length;

    if (notificationCount) {
        notificationCount.textContent = unread > 99 ? '99+' : String(unread);
        notificationCount.hidden = unread === 0;
    }

    if (summary) {
        summary.textContent =
            items.length + ' saved notification' +
            (items.length === 1 ? '' : 's') +
            ' · ' + unread + ' unread';
    }
}

function addNotification(data) {
    if (!data || typeof data !== 'object') return null;

    const title = String(
        data.title || data.subject || 'TECHCENTER Announcement'
    ).trim();

    const message = String(
        data.message || data.body || data.text || ''
    ).trim();

    if (!message && !title) return null;

    const items = loadNotifications();

    // Prevent duplicate notifications.
    const sourceId = data.id || data.notification_id || '';

    if (sourceId) {
        const existing = items.find(function (item) {
            return item.sourceId === String(sourceId);
        });

        if (existing) {
            updateNotificationCount();
            return existing;
        }
    }

    const notification = {
        id: 'tc_' + Date.now() + '_' +
            Math.random().toString(36).slice(2, 9),

        sourceId: sourceId ? String(sourceId) : '',
        title: title,
        message: message,
        date: data.date ||
              data.timestamp ||
              new Date().toISOString(),
        url: data.url || '',
        type: data.type || 'announcement',
        read: false
    };

    items.unshift(notification);

    saveNotifications(items);
    updateNotificationCount();

    if (overlay && !overlay.hidden) {
        renderNotificationList();
    }

    return notification;
}

// Allow the early notification receiver to save directly to the inbox.
inboxAddNotification = addNotification;

// Transfer guest notifications into the logged-in user's inbox.
migrateGuestNotifications();

function formatNotificationDate(value) {
    const date = new Date(value);

    if (Number.isNaN(date.getTime())) return '';

    return date.toLocaleString();
}

function renderNotificationList() {
    const items = loadNotifications();

    list.replaceChildren();
    detail.hidden = true;
    list.hidden = false;
    empty.hidden = items.length > 0;

    items.forEach(function (item) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'android-notification-item' +
            (item.read ? '' : ' unread');

        const content = document.createElement('div');
        content.className = 'android-notification-item-content';

        const title = document.createElement('div');
        title.className = 'android-notification-item-title';
        title.textContent = item.title;

        const message = document.createElement('div');
        message.className = 'android-notification-item-message';
        message.textContent = item.message;

        const date = document.createElement('div');
        date.className = 'android-notification-item-date';
        date.textContent = formatNotificationDate(item.date);

        content.append(title, message, date);
        button.appendChild(content);

        if (!item.read) {
            const dot = document.createElement('span');
            dot.className = 'android-notification-unread-dot';
            button.appendChild(dot);
        }

        button.addEventListener('click', function () {
            openNotification(item.id);
        });

        list.appendChild(button);
    });

    updateNotificationCount();
}

function openNotification(id) {
    const items = loadNotifications();
    const item = items.find(notification => notification.id === id);

    if (!item) return;

    item.read = true;
    saveNotifications(items);

    list.hidden = true;
    empty.hidden = true;
    detail.hidden = false;

    detailTitle.textContent = item.title;
    detailDate.textContent = formatNotificationDate(item.date);
    detailMessage.textContent = item.message;

    detailLink.hidden = true;
    detailLink.removeAttribute('href');

    // Only allow links back to this website.
    if (item.url) {
        try {
            const safeUrl = new URL(item.url, window.location.origin);

            if (safeUrl.origin === window.location.origin) {
                detailLink.href = safeUrl.href;
                detailLink.hidden = false;
            }
        } catch (error) {
            console.warn('Invalid notification URL.');
        }
    }

    updateNotificationCount();
}

function openInbox() {
    if (!overlay) return;

    overlay.hidden = false;
    document.body.style.overflow = 'hidden';
    renderNotificationList();
}

function closeInbox() {
    if (!overlay) return;

    overlay.hidden = true;
    document.body.style.overflow = '';
}

if (notificationButton) {
    notificationButton.addEventListener('click', openInbox);
}

if (closeButton) {
    closeButton.addEventListener('click', closeInbox);
}

if (overlay) {
    overlay.addEventListener('click', function (event) {
        if (event.target === overlay) closeInbox();
    });
}

if (backButton) {
    backButton.addEventListener('click', renderNotificationList);
}

if (markAllButton) {
    markAllButton.addEventListener('click', function () {
        const items = loadNotifications();

        items.forEach(item => {
            item.read = true;
        });

        saveNotifications(items);
        renderNotificationList();
    });
}

if (clearButton) {
    clearButton.addEventListener('click', function () {
        if (!confirm('Clear all saved notifications? This cannot be undone.')) {
            return;
        }

        saveNotifications([]);
        renderNotificationList();
    });
}

/* ==========================================
   TECHCENTER SEQUENTIAL IN-APP NOTIFICATIONS
========================================== */

// Persistent queue for this logged-in user's notifications.
const DISPLAY_QUEUE_KEY = STORAGE_KEY + '_display_queue';
const DISPLAY_SEEN_KEY = STORAGE_KEY + '_display_seen';

let notificationDisplayQueue = [];
let notificationDisplaySeen = [];

try {
    const savedQueue = JSON.parse(
        localStorage.getItem(DISPLAY_QUEUE_KEY) || '[]'
    );

    const savedSeen = JSON.parse(
        localStorage.getItem(DISPLAY_SEEN_KEY) || '[]'
    );

    notificationDisplayQueue = Array.isArray(savedQueue)
        ? savedQueue
        : [];

    notificationDisplaySeen = Array.isArray(savedSeen)
        ? savedSeen
        : [];
} catch (error) {
    console.error('Could not restore notification display queue:', error);
}

function saveDisplayQueue() {
    try {
        localStorage.setItem(
            DISPLAY_QUEUE_KEY,
            JSON.stringify(notificationDisplayQueue)
        );

        localStorage.setItem(
            DISPLAY_SEEN_KEY,
            JSON.stringify(notificationDisplaySeen.slice(-500))
        );
    } catch (error) {
        console.error('Could not save notification display queue:', error);
    }
}

// Create the in-app card in JavaScript; no template or MainActivity edit needed.
let pushPopup = document.getElementById('tc-push-popup');

if (!pushPopup) {
    pushPopup = document.createElement('section');
    pushPopup.id = 'tc-push-popup';
    pushPopup.setAttribute('role', 'alertdialog');
    pushPopup.setAttribute('aria-live', 'polite');
    pushPopup.style.cssText = `
        position:fixed;top:max(18px,env(safe-area-inset-top));
        left:12px;right:12px;z-index:2147483647;display:none;
        flex-direction:column;gap:0;overflow:hidden;border-radius:22px;
        background:#fff;color:#0f2341;box-shadow:0 14px 42px rgba(2,12,30,.32);
        font-family:Arial,sans-serif;
    `;

    const header = document.createElement('div');
    header.style.cssText = `display:flex;align-items:center;gap:14px;padding:18px 20px;
        color:#fff;background:linear-gradient(110deg,#005bbb,#692dbe,#e16923);`;

    const icon = document.createElement('span');
    icon.textContent = '🔔';
    icon.style.cssText = 'font-size:29px;';

    const heading = document.createElement('div');
    heading.style.cssText = 'min-width:0;';

    const brand = document.createElement('strong');
        brand.textContent = 'TECHCENTER SCHOOL PORTAL';
    brand.style.cssText = 'display:block;font-size:11px;letter-spacing:.7px;';

    const subtitle = document.createElement('div');
    subtitle.textContent = 'You have a new notification';
    subtitle.style.cssText = 'font-size:13px;margin-top:5px;';

    heading.append(brand, subtitle);
    header.append(icon, heading);

    const content = document.createElement('div');
    content.style.cssText = 'padding:20px 22px 8px;';

    const title = document.createElement('strong');
    title.id = 'tc-push-popup-title';
    title.style.cssText = 'display:block;font-size:19px;line-height:1.4;color:#0f2341;';

    const message = document.createElement('div');
    message.id = 'tc-push-popup-message';
    message.style.cssText = `font-size:14px;line-height:1.65;color:#415066;
        white-space:pre-wrap;overflow-wrap:anywhere;max-height:42vh;overflow-y:auto;margin-top:10px;`;

    content.append(title, message);

    const footer = document.createElement('div');
    footer.style.cssText = 'display:flex;align-items:center;justify-content:space-between;gap:10px;padding:12px 20px 20px;';

    const alertToggle = document.createElement('button');
    alertToggle.id = 'tc-push-alert-toggle';
    alertToggle.type = 'button';
    alertToggle.style.cssText = 'border:1px solid #d7e0ed;border-radius:10px;padding:9px 11px;background:#f4f7fb;color:#24364d;font-size:11px;font-weight:700;';

    const close = document.createElement('button');
    close.id = 'tc-push-popup-close';
    close.type = 'button';
    close.textContent = 'GOT IT';
    close.style.cssText = `min-width:125px;min-height:46px;border:0;border-radius:12px;
        padding:10px 20px;background:linear-gradient(110deg,#005bbb,#4b41be);
        color:#fff;font-size:13px;font-weight:800;letter-spacing:.5px;box-shadow:0 3px 9px rgba(0,70,160,.2);`;

    footer.append(alertToggle, close);
    pushPopup.append(header, content, footer);
    document.body.appendChild(pushPopup);
}

const pushPopupTitle =
    document.getElementById('tc-push-popup-title');

const pushPopupMessage =
    document.getElementById('tc-push-popup-message');

const pushPopupClose =
    document.getElementById('tc-push-popup-close');

let activeDisplayNotificationId = null;

function updateInAppAlertToggleLabels() {
    const label = inAppAlertsEnabled ? 'Pop-up alerts: ON' : 'Pop-up alerts: OFF';
    const popupToggle = document.getElementById('tc-push-alert-toggle');
    const inboxToggle = document.getElementById('tc-inbox-alert-toggle');

    if (popupToggle) popupToggle.textContent = label;
    if (inboxToggle) inboxToggle.textContent = label;
}

function setInAppAlertsEnabled(enabled) {
    inAppAlertsEnabled = !!enabled;
    localStorage.setItem(IN_APP_ALERTS_KEY, String(inAppAlertsEnabled));
    updateInAppAlertToggleLabels();

    if (inAppAlertsEnabled) {
        showNextQueuedNotification();
    } else {
        // Keep pending items queued and saved; only hide their pop-up display.
        if (pushPopup) {
            pushPopup.hidden = true;
            pushPopup.style.display = 'none';
        }

        activeDisplayNotificationId = null;
    }
}

// Add a second access point inside the Alerts inbox so the user can turn
// pop-ups back on after switching them off in a card.
if (summary && summary.parentElement && !document.getElementById('tc-inbox-alert-toggle')) {
    const inboxToggle = document.createElement('button');
    inboxToggle.id = 'tc-inbox-alert-toggle';
    inboxToggle.type = 'button';
    inboxToggle.style.cssText = 'margin:8px 0 10px;border:1px solid #d7e0ed;border-radius:10px;padding:9px 12px;background:#f4f7fb;color:#24364d;font-size:12px;font-weight:700;';

    inboxToggle.addEventListener('click', function () {
        setInAppAlertsEnabled(!inAppAlertsEnabled);
    });

    summary.parentElement.appendChild(inboxToggle);
}

const popupAlertToggle = document.getElementById('tc-push-alert-toggle');

if (popupAlertToggle) {
    popupAlertToggle.addEventListener('click', function (event) {
        event.preventDefault();
        event.stopPropagation();
        setInAppAlertsEnabled(!inAppAlertsEnabled);
    });
}

updateInAppAlertToggleLabels();

function showNextQueuedNotification() {
    if (!pushPopup || !pushPopupTitle || !pushPopupMessage) return;

    if (!inAppAlertsEnabled) {
        pushPopup.hidden = true;
        pushPopup.style.display = 'none';
        activeDisplayNotificationId = null;
        return;
    }

    // Remove queue entries that no longer exist in the user's inbox.
    const savedItems = loadNotifications();

    notificationDisplayQueue = notificationDisplayQueue.filter(id =>
        savedItems.some(item => item.id === id)
    );

    saveDisplayQueue();

    if (!notificationDisplayQueue.length) {
        activeDisplayNotificationId = null;
        pushPopup.hidden = true;
        pushPopup.style.display = 'none';
        return;
    }

    const nextId = notificationDisplayQueue[0];
    const notification = savedItems.find(item => item.id === nextId);

    if (!notification) {
        notificationDisplayQueue.shift();
        saveDisplayQueue();
        showNextQueuedNotification();
        return;
    }

    activeDisplayNotificationId = notification.id;

    pushPopupTitle.textContent =
        notification.title || 'TECHCENTER Announcement';

    pushPopupMessage.textContent = notification.message || '';
    pushPopup.dataset.notificationId = notification.id;

    pushPopup.hidden = false;
    pushPopup.style.display = 'flex';
    pushPopup.style.zIndex = '2147483647';
}

function dismissCurrentPushNotification() {
    if (!notificationDisplayQueue.length) {
        showNextQueuedNotification();
        return;
    }

    const dismissedId = notificationDisplayQueue.shift();

    if (dismissedId) {
        notificationDisplaySeen.push(dismissedId);
    }

    saveDisplayQueue();
    activeDisplayNotificationId = null;

    // Immediately display the next queued notification.
    showNextQueuedNotification();
}

function enqueuePushNotification(notificationId) {
    if (!notificationId) return;

    // Do not display the same notification repeatedly.
    if (notificationDisplaySeen.includes(notificationId)) return;

    // Do not add the same notification twice to the queue.
    if (notificationDisplayQueue.includes(notificationId)) return;

    notificationDisplayQueue.push(notificationId);
    saveDisplayQueue();

    // If another notification is already showing, leave it alone.
    if (!activeDisplayNotificationId) {
        showNextQueuedNotification();
    }
}

// Dismiss button.
if (pushPopupClose) {
    pushPopupClose.addEventListener('click', function (event) {
        event.preventDefault();
        event.stopPropagation();
        dismissCurrentPushNotification();
    });
}

// Tapping the notification opens its complete message in Alerts.
if (pushPopup) {
    pushPopup.addEventListener('click', function (event) {
        if (event.target.closest('#tc-push-popup-close, #tc-push-alert-toggle')) return;

        const notificationId = activeDisplayNotificationId;

        if (!notificationId) return;

        // Remove the current notification from the display queue.
        notificationDisplayQueue =
            notificationDisplayQueue.filter(id => id !== notificationId);

        notificationDisplaySeen.push(notificationId);
        saveDisplayQueue();

        activeDisplayNotificationId = null;

        pushPopup.hidden = true;
        pushPopup.style.display = 'none';

        if (overlay && list && detail) {
            openInbox();
            openNotification(notificationId);
        }

        // Keep the remaining notifications moving.
        showNextQueuedNotification();
    });
}

// Save every notification in Alerts and add it to the display queue.
function handleTechcenterNotification(data) {
    if (!data || typeof data !== 'object') return;

    const notification = {
        ...data,

        id: data.id || data.notification_id || '',

        title:
            data.title ||
            data.subject ||
            'TECHCENTER Announcement',

        message: String(
            data.message ||
            data.body ||
            data.text ||
            ''
        ).trim(),

        date:
            data.date ||
            data.timestamp ||
            new Date().toISOString(),

        type: data.type || 'announcement',
        url: data.url || ''
    };

    if (!notification.message) {
        console.warn('TECHCENTER: Empty notification received.');
        return;
    }

    // Save to the existing logged-in user's Alerts inbox.
    const savedNotification = addNotification(notification);

    if (!savedNotification) return;

    updateNotificationCount();

    // Queue it instead of replacing the notification already on screen.
    enqueuePushNotification(savedNotification.id);
}

// Register the central handler.
window.__tcHandleNotification = handleTechcenterNotification;


/* ==========================================
   LOAD PORTAL ANNOUNCEMENTS INTO ALERTS
   Runs when the student reaches Portal Selection.
========================================== */

(function loadPortalAnnouncementsIntoAlerts() {

    const announcementElement = document.getElementById(
        'tc-portal-announcements'
    );

    if (!announcementElement) return;

    try {
        const announcements = JSON.parse(
            announcementElement.textContent || '[]'
        );

        if (!Array.isArray(announcements)) return;

        announcements.forEach(function (announcement) {

            if (!announcement || !announcement.id) return;

            handleTechcenterNotification({
                id: announcement.id,
                title: announcement.title,
                message: announcement.message,
                date: announcement.date,
                type: 'announcement',
                url: announcement.url || ''
            });

        });

    } catch (error) {
        console.error(
            'TECHCENTER: Could not load portal announcements:',
            error
        );
    }

})();


// Process notifications that arrived before the inbox was ready.
pendingInboxNotifications
    .splice(0)
    .forEach(function (notification) {
        handleTechcenterNotification(notification);
    });

// Queue notifications that were received before login and
// have just been transferred into this user's Alerts inbox.
migratedNotificationIds.forEach(function (id) {
    enqueuePushNotification(id);
});

// Restore notifications that were already waiting before navigation.
showNextQueuedNotification();

/* ======================================
   SAVE DJANGO FLASH MESSAGES
====================================== */

document.querySelectorAll('#flash-container .flash-message').forEach(function (element) {
    const message = element.textContent.trim();

    if (!message) return;

    const flashNotification = addNotification({
        title: 'Portal notification',
        message: message,
        type: 'django-message'
    });

    if (flashNotification) {
        enqueuePushNotification(flashNotification.id);
    }
});

updateNotificationCount();

})();

/* ==========================================
   TECHCENTER ROLE-BASED BOTTOM NAVIGATION
   BASE TEMPLATE - ANDROID APP ONLY
========================================== */

(function () {
    'use strict';

    const root = document.documentElement;

    // Android app only.
    if (!root.classList.contains('techcenter-android-app')) return;

    const userElement = document.getElementById('techcenter-android-user');
    const navigation = document.getElementById('techcenter-app-navigation');

    // Do not display navigation for unauthenticated users.
    if (!userElement || !navigation) return;

    const role = userElement.dataset.role || '';
    const schoolId = userElement.dataset.schoolId || '';

    const schoolFallback = '/portal-selection/';

    const groups = {
        student: [
            ['⌂', 'Dashboard', '/students/'],
            ['▤', 'My Results', '/results/student/portal/'],
            ['▣', 'Assignments', '/assignments/'],
            ['▧', 'Lesson Notes', '/notes/'],
            ['✎', 'CBT Exams', '/cbt/'],
                        ['₦', 'Payments', '/finance/student/']
        ],

        teacher: [
            ['⌂', 'Dashboard', '/teachers/dashboard/'],
            ['▤', 'Results', '/teachers/results/'],
            ['▣', 'Assignments', '/assignments/'],
            ['◷', 'Attendance', schoolId
                ? '/school_admin/' + schoolId + '/attendance/'
                : schoolFallback],
            ['✎', 'CBT Exams', '/school_admin/'],
            ['▧', 'Lesson Notes', '/notes/'],
            ['◎', 'Live Classes', '/liveclass/']
        ],

        schooladmin: [
            ['⌂', 'Dashboard', schoolId
                ? '/school_admin/school_admin/' + schoolId + '/'
                : schoolFallback],
            ['✎', 'Bulk Scores', schoolId
                ? '/results/school/' + schoolId + '/scores/'
                : schoolFallback],
            ['◈', 'Psychomotor & Affective', schoolId
                ? '/results/bulk_psycho_affective/' + schoolId + '/'
                : schoolFallback],
            ['⇩', 'Bulk Results Download', schoolId
                ? '/results/school/' + schoolId + '/bulk-results/select/'
                : schoolFallback],
            ['♙', 'Students', schoolId
                ? '/school_admin/' + schoolId + '/'
                : schoolFallback],
            ['♟', 'Teachers', schoolId
                ? '/school_admin/' + schoolId + '/teachers/'
                : schoolFallback],
            ['▦', 'Classes', schoolId
                ? '/school_admin/' + schoolId + '/classes/'
                : schoolFallback],
            ['◷', 'Attendance', schoolId
                ? '/school_admin/' + schoolId + '/attendance/'
                : schoolFallback],
            ['✎', 'CBT', schoolId
                ? '/school_admin/admin/' + schoolId + '/'
                : schoolFallback],
            ['▣', 'Assignments', '/assignments/'],
            ['▧', 'Lesson Notes', '/notes/'],
            ['₦', 'Finance', '/finance/']
        ],

        accountant: [
            ['⌂', 'Dashboard', '/finance/'],
            ['▤', 'Invoices', '/finance/invoices/'],
            ['₦', 'Payments', '/finance/payments/'],
            ['＋', 'Create Invoices', '/finance/invoice/create/'],
            ['▧', 'Expenses', '/finance/expenses/']
        ],

        superadmin: [
            ['⌂', 'Dashboard', '/portal-selection/']
        ]
    };

    const menuItems = groups[role];

    if (!menuItems) return;

    // Build the navigation container.
    navigation.replaceChildren();

    const popup = document.createElement('div');
    popup.id = 'tc-role-nav-popup';

    const bottomItems = document.createElement('div');
    bottomItems.id = 'tc-role-nav-items';

    function createNavIcon(name) {
        const paths = {
            home: 'M3 10.5 12 3l9 7.5M5.5 9v11h13V9M9 20v-6h6v6',
            results: 'M5 3h14v18H5zM8 8h8M8 12h8M8 16h5',
            assignments: 'M8 4h8M9 3h6v3H9zM6 5H4v16h16V5h-2M8 11h8M8 15h8',
            notes: 'M5 3h14v18H5zM8 8h8M8 12h8M8 16h5',
            exam: 'M4 4h16v16H4zM8 8h8M8 12h8M8 16h4',
            payment: 'M12 2v20M17 6H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6',
            attendance: 'M8 3v3M16 3v3M4 8h16M5 5h14v16H5zM8 13l2.5 2.5L16 10',
            download: 'M12 3v12M7 10l5 5 5-5M4 20h16',
            students: 'M16 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M10 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8M20 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75',
            teachers: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8M4 21a8 8 0 0 1 16 0M18 8h4M20 6v4',
            classes: 'M3 4h18v16H3zM3 9h18M9 9v11M15 9v11',
            live: 'M3 8h18v12H3zM8 8l2-4h4l2 4M10 14l5 3-5 3z',
            profile: 'M20 21a8 8 0 0 0-16 0M12 13a4 4 0 1 0 0-8 4 4 0 0 0 0 8',
            settings: 'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8M19.4 15a1.7 1.7 0 0 0 .34 1.88l.06.06-1.7 2.94-.08-.02a1.7 1.7 0 0 0-1.7.49l-.06.06h-3.4l-.04-.08a1.7 1.7 0 0 0-1.48-.98 1.7 1.7 0 0 0-1.48.98l-.04.08h-3.4l-.06-.06a1.7 1.7 0 0 0-1.7-.49l-.08.02-1.7-2.94.06-.06A1.7 1.7 0 0 0 3.4 15l-.08-.04v-3.4l.08-.04a1.7 1.7 0 0 0 .98-1.48 1.7 1.7 0 0 0-.98-1.48l-.08-.04V5.12l.08-.04a1.7 1.7 0 0 0 1.48-.98l.04-.08h3.4l.04.08a1.7 1.7 0 0 0 1.48.98 1.7 1.7 0 0 0 1.48-.98l.04-.08h3.4l.06.06a1.7 1.7 0 0 0 1.7.49l.08-.02 1.7 2.94-.06.06A1.7 1.7 0 0 0 19.4 9l.08.04v3.4z',
            logout: 'M10 17l5-5-5-5M15 12H3M12 3h7a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-7',
            finance: 'M3 6h18v13H3zM3 10h18M7 15h4',
            plus: 'M12 5v14M5 12h14',
            psychomotor: 'M12 3v18M3 12h18M5.6 5.6l12.8 12.8M18.4 5.6 5.6 18.4',
            generic: 'M4 4h16v16H4zM8 8h8M8 12h8M8 16h5'
        };

        const svgNS = 'http://www.w3.org/2000/svg';
        const svg = document.createElementNS(svgNS, 'svg');

        svg.setAttribute('viewBox', '0 0 24 24');
        svg.setAttribute('fill', 'none');
        svg.setAttribute('stroke', 'currentColor');
        svg.setAttribute('stroke-width', '1.8');
        svg.setAttribute('stroke-linecap', 'round');
        svg.setAttribute('stroke-linejoin', 'round');
        svg.setAttribute('aria-hidden', 'true');

        const path = document.createElementNS(svgNS, 'path');
        path.setAttribute('d', paths[name] || paths.generic);
        svg.appendChild(path);

        return svg;
    }

    function getNavIconName(label) {
        const names = {
            'Dashboard': 'home',
            'My Results': 'results',
            'Results': 'results',
            'Assignments': 'assignments',
            'Lesson Notes': 'notes',
            'CBT Exams': 'exam',
            'CBT': 'exam',
            'Payments': 'payment',
            'Invoices': 'results',
            'Create Invoices': 'plus',
            'Expenses': 'finance',
            'Finance': 'finance',
            'Attendance': 'attendance',
            'Bulk Scores': 'results',
            'Psychomotor & Affective': 'psychomotor',
            'Bulk Results Download': 'download',
            'Students': 'students',
            'Teachers': 'teachers',
            'Classes': 'classes',
            'Live Classes': 'live',
            'Profile': 'profile',
            'Logout': 'logout',
            'Settings': 'settings'
        };

        return names[label] || 'generic';
    }

   
    
/* ==========================================
   NAVIGATION ACTIVE STATE + NEW FEATURES
========================================== */

// Register newly introduced features here.
// The date is the last day the NEW badge should appear.
const NEW_FEATURES = {
        // '/results/transcripts/': '2026-12-24',
    // '/results/broadsheet/select/': '2026-12-24',
};

function normalizeNavPath(path) {
    try {
        const url = new URL(path, window.location.origin);
        let pathname = url.pathname;

        if (pathname.length > 1) {
            pathname = pathname.replace(/\/+$/, '');
        }

        return pathname;
    } catch (error) {
        return '';
    }
}

function isNewFeature(path) {
    const expiry = NEW_FEATURES[path];

    if (!expiry) return false;

    // Keep the badge through the configured expiry date.
    const today = new Date();
    today.setHours(0, 0, 0, 0);

    const expiryDate = new Date(expiry + 'T23:59:59');

    return !Number.isNaN(expiryDate.getTime()) &&
           today <= expiryDate;
}

function createLink(item, popupLink) {
    const link = document.createElement('a');

    link.href = item[2];

    link.className = popupLink
        ? 'tc-role-popup-link'
        : 'tc-role-nav-link';

    const icon = document.createElement('span');

    icon.className = popupLink
        ? 'tc-role-popup-icon'
        : 'tc-role-nav-icon';

    icon.appendChild(
        createNavIcon(getNavIconName(item[1]))
    );

    const label = document.createElement('span');

    label.className = popupLink
        ? 'tc-role-popup-label'
        : 'tc-role-nav-label';

    label.textContent = item[1];

    link.append(icon, label);

    // Mark newly introduced features.
    const featurePath = normalizeNavPath(item[2]);

    if (isNewFeature(featurePath)) {
        const badge = document.createElement('span');

        badge.className = 'tc-new-feature-badge';
        badge.textContent = 'NEW';

        link.appendChild(badge);
    }

    return link;
}

    // First four role-specific links appear in the bottom bar.
    menuItems.slice(0, 4).forEach(function (item) {
        bottomItems.appendChild(createLink(item, false));
    });

    // Remaining role-specific links appear in the Settings popup.
    menuItems.slice(4).forEach(function (item) {
        popup.appendChild(createLink(item, true));
    });

    // Profile link.
    const profileLink = createLink(
        ['♙', 'Profile', '/students/profile/'],
        true
    );

    if (popup.children.length) {
        const divider = document.createElement('div');
        divider.className = 'tc-role-popup-divider';
        popup.appendChild(divider);
    }

    popup.appendChild(profileLink);

    // Logout link with native Android confirmation.
    const logoutLink = createLink(
        ['⇥', 'Logout', '/logout/'],
        true
    );

    logoutLink.classList.add('tc-role-logout');

    logoutLink.addEventListener('click', function (event) {
        event.preventDefault();

        const confirmed = window.confirm(
            'Are you sure you want to log out of your TECHCENTER account?'
        );

        if (confirmed) {
            window.location.href = logoutLink.href;
        }
    });

    popup.appendChild(logoutLink);

    // Settings button.
    const settingsButton = document.createElement('button');
    settingsButton.type = 'button';
    settingsButton.className = 'tc-role-nav-settings';
    settingsButton.setAttribute('aria-label', 'Open Settings menu');
    settingsButton.setAttribute('aria-expanded', 'false');

    const settingsIcon = document.createElement('span');
    settingsIcon.className = 'tc-role-nav-icon';
    settingsIcon.appendChild(createNavIcon('settings'));

    const settingsLabel = document.createElement('span');
    settingsLabel.className = 'tc-role-nav-label';
    settingsLabel.textContent = 'Settings';

    settingsButton.append(settingsIcon, settingsLabel);

    settingsButton.addEventListener('click', function (event) {
        event.preventDefault();
        event.stopPropagation();

        const isOpen = !popup.classList.contains('tc-open');

        popup.classList.toggle('tc-open', isOpen);

        settingsButton.setAttribute(
            'aria-expanded',
            String(isOpen)
        );
    });

    // Close the popup when another area is tapped.
    document.addEventListener('click', function (event) {
        if (
            !popup.contains(event.target) &&
            !settingsButton.contains(event.target)
        ) {
            popup.classList.remove('tc-open');
            settingsButton.setAttribute('aria-expanded', 'false');
        }
    });

    // Close the popup when a navigation link is selected.
    popup.addEventListener('click', function (event) {
        if (event.target.closest('a')) {
            popup.classList.remove('tc-open');
            settingsButton.setAttribute('aria-expanded', 'false');
        }
    });

    bottomItems.appendChild(settingsButton);
    navigation.append(popup, bottomItems);


/* ==========================================
   AUTOMATIC ACTIVE NAVIGATION DETECTION
========================================== */

const currentPath = normalizeNavPath(
    window.location.pathname
);

const allNavigationLinks = Array.from(
    navigation.querySelectorAll(
        '.tc-role-nav-link, .tc-role-popup-link'
    )
);

// Find the most specific matching URL.
// This avoids a broad route incorrectly highlighting
// a more specific page.
let activeLink = null;
let longestMatch = -1;

allNavigationLinks.forEach(function (link) {

    const linkPath = normalizeNavPath(link.getAttribute('href'));

    if (!linkPath) return;

    const matches =
        currentPath === linkPath ||
        (linkPath !== '/' && currentPath.startsWith(linkPath + '/'));

    if (matches && linkPath.length > longestMatch) {
        activeLink = link;
        longestMatch = linkPath.length;
    }

});

if (activeLink) {

    activeLink.classList.add('tc-nav-active');
    activeLink.setAttribute('aria-current', 'page');

    // If the active page is inside Settings,
    // highlight the Settings button as well.
    if (activeLink.classList.contains('tc-role-popup-link')) {
        settingsButton.classList.add('tc-nav-active');
    }

}

    // Display the new navigation.
    root.classList.add('tc-has-role-nav');
    navigation.style.display = 'block';

})();


// ==========================================
// FIX: ANDROID TRANSCRIPTS LINK NAVIGATION
// Prevent the native print handler from
// intercepting the Transcripts dashboard link.
// ==========================================

(function () {
    document.addEventListener('click', function (event) {

        var link = event.target.closest('a[href]');

        if (!link) return;

        var targetUrl;

        try {
            targetUrl = new URL(link.href, window.location.href);
        } catch (error) {
            return;
        }

        // Only handle the Student Transcripts list page.
        if (
            targetUrl.origin !== window.location.origin ||
            targetUrl.pathname.replace(/\/+$/, '') !== '/results/transcripts'
        ) {
            return;
        }

        // Stop the Android injected print listener
        // and allow normal page navigation.
        event.preventDefault();
        event.stopPropagation();
        event.stopImmediatePropagation();

        window.location.assign(targetUrl.href);

    }, true);
})();



/* ==========================================
   TECHCENTER ANDROID — TRANSCRIPT PDF PRINT FIX
   Hide app navigation and correct WebView pagination
========================================== */

(function () {
    'use strict';

    const printStyle = document.createElement('style');

    printStyle.id = 'tc-android-print-navigation-fix';

    printStyle.textContent = `
        @media print {

            @page {
                size: A4 portrait;
                margin: 10mm;
            }

            /* Reset the page itself */
            html,
            body {
                width: 100% !important;
                height: auto !important;
                min-height: 0 !important;
                margin: 0 !important;
                padding: 0 !important;
                overflow: visible !important;
                zoom: 1 !important;
                transform: none !important;
                background: #fff !important;
                -webkit-print-color-adjust: exact !important;
                print-color-adjust: exact !important;
            }

            /* Remove Android top toolbar */
            #android-display-toolbar,

            /* Remove Android bottom navigation */
            #techcenter-app-navigation,

            /* Remove role navigation popup */
            #tc-role-nav-popup,
            #tc-role-nav-items,
            .tc-role-nav-link,
            .tc-role-nav-settings,
            .tc-role-popup-link,

            /* Remove notification popups and overlays */
            #tc-push-popup,
            #tc-guest-push-popup,
            #android-notification-overlay {

                display: none !important;
                visibility: hidden !important;
            }

            /* Remove reserved navigation space */
            html.tc-has-role-nav body {
                padding-bottom: 0 !important;
            }

            html.tc-has-role-nav {
                scroll-padding-bottom: 0 !important;
            }

            /* Reset Android's interactive zoom */
            #android-zoom-content {
                display: block !important;
                width: 100% !important;
                max-width: 100% !important;
                height: auto !important;
                min-height: 0 !important;
                margin: 0 !important;
                padding: 0 !important;
                overflow: visible !important;
                zoom: 1 !important;
                transform: none !important;
                position: static !important;
            }

            /* Transcript document */
            .transcript-document {
                display: block !important;
                position: static !important;
                width: 100% !important;
                max-width: 100% !important;
                height: auto !important;
                min-height: 0 !important;
                margin: 0 !important;
                padding: 0 !important;
                overflow: visible !important;
                zoom: 1 !important;
                transform: none !important;

                break-before: auto !important;
                break-after: auto !important;
                break-inside: auto !important;

                page-break-before: auto !important;
                page-break-after: auto !important;
                page-break-inside: auto !important;
            }

            /* Allow transcript sections to flow naturally */
            .school-header,
            .student-panel,
            .session,
            .closing-section,
            .comment-box,
            .summary-table,
            .subject-highlights,
            .footer-note {

                position: static !important;
                height: auto !important;
                min-height: 0 !important;
                max-width: 100% !important;
                overflow: visible !important;

                break-before: auto !important;
                break-after: auto !important;
                break-inside: auto !important;

                page-break-before: auto !important;
                page-break-after: auto !important;
                page-break-inside: auto !important;
            }

            .school-header {
                width: 100% !important;
                margin-bottom: 10px !important;
            }

            .school-logo {
                width: 65px !important;
                height: 65px !important;
                object-fit: contain !important;
            }

            .student-panel {
                width: 100% !important;
                margin-bottom: 12px !important;
            }

            .session {
                display: block !important;
                width: 100% !important;
                margin-top: 12px !important;
            }

            .session-heading,
            .class-label,
            .summary-title {
                break-after: avoid !important;
                page-break-after: avoid !important;
            }

            /* Results table */
            .results-table {
                display: table !important;
                width: 100% !important;
                min-width: 0 !important;
                max-width: 100% !important;
                table-layout: fixed !important;
                border-collapse: collapse !important;
                border-spacing: 0 !important;
                margin-bottom: 10px !important;
                break-inside: auto !important;
                page-break-inside: auto !important;
            }

            .results-table thead {
                display: table-header-group !important;
            }

            .results-table tbody {
                display: table-row-group !important;
            }

            .results-table tr {
                break-inside: avoid !important;
                page-break-inside: avoid !important;
            }

            .results-table th,
            .results-table td {
                font-size: 7px !important;
                padding: 4px 2px !important;
                white-space: normal !important;
                overflow-wrap: break-word !important;
                word-wrap: break-word !important;
            }

            .results-table th:first-child,
            .results-table td:first-child {
                width: 24% !important;
            }

            /* Summary */
            .summary-table {
                width: 100% !important;
                margin: 0 0 10px !important;
                border-collapse: collapse !important;
                border-spacing: 0 !important;
                table-layout: fixed !important;
            }

            .summary-card {
                padding: 6px 3px !important;
            }

            .summary-card .value {
                font-size: 11px !important;
            }

            /* Subject highlights */
            .subject-highlights {
                width: 100% !important;
                margin-bottom: 8px !important;
                table-layout: fixed !important;
                border-collapse: collapse !important;
            }

            .subject-highlights td {
                width: 50% !important;
                padding: 6px !important;
            }

            /* Comments */
            .comment-box {
                display: block !important;
                width: 100% !important;
                margin-top: 7px !important;
                padding: 7px 9px !important;
                white-space: normal !important;
                overflow-wrap: break-word !important;
            }

            .comment-box p {
                margin: 0 !important;
                orphans: 2;
                widows: 2;
            }

            /* Official stamp and signature */
            .closing-section {
                width: 100% !important;
                margin-top: 18px !important;
            }

            .signature-table {
                width: 100% !important;
                table-layout: fixed !important;
                border-collapse: collapse !important;
            }

            .signature-table tr {
                break-inside: avoid !important;
                page-break-inside: avoid !important;
            }

            .approval-images {
                min-height: 65px !important;
            }

            .stamp-image {
                max-width: 85px !important;
                max-height: 70px !important;
                object-fit: contain !important;
            }

            .signature-image {
                max-width: 105px !important;
                max-height: 45px !important;
                object-fit: contain !important;
            }

            /* Footer */
            .footer-note {
                width: 100% !important;
                margin-top: 12px !important;
                padding-top: 6px !important;
            }

            img {
                max-width: 100% !important;
            }
        }
    `;

    if (!document.getElementById(printStyle.id)) {
        document.head.appendChild(printStyle);
    }

})();
