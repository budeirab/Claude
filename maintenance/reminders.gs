/**
 * Preventive maintenance reminders.
 *
 * Paste this whole file into the spreadsheet's Apps Script editor
 * (Extensions > Apps Script), save, reload the sheet, then choose
 * Maintenance > Turn on daily reminders.
 *
 * Every day at the hour set on the Settings tab it emails (and optionally
 * texts) a list of tasks that are overdue or due within the lead time.
 * Nothing is sent on days when nothing is due.
 */

var CHECKLIST_TAB = 'Checklist';
var SETTINGS_TAB = 'Settings';

// Settings tab cells
var CELL_EMAIL = 'B2';
var CELL_SMS = 'B3';
var CELL_LEAD_DAYS = 'B4';
var CELL_SEND_HOUR = 'B5';
var CELL_LAST_SENT = 'B6';

// Checklist columns (1-based)
var COL_TASK = 1;
var COL_CATEGORY = 2;
var COL_EVERY = 3;
var COL_LAST_DONE = 4;
var COL_NEXT_DUE = 5;
var COL_NOTES = 8;

function onOpen() {
  SpreadsheetApp.getUi()
    .createMenu('Maintenance')
    .addItem('Mark selected task done (today)', 'markSelectedDone')
    .addSeparator()
    .addItem('Send reminder now', 'sendRemindersNow')
    .addItem('Turn on daily reminders', 'installDailyTrigger')
    .addItem('Turn off daily reminders', 'removeDailyTrigger')
    .addToUi();
}

/** Creates (or recreates) the once-a-day trigger. */
function installDailyTrigger() {
  removeTriggers_();
  var settings = readSettings_();
  ScriptApp.newTrigger('sendReminders')
    .timeBased()
    .everyDays(1)
    .atHour(settings.sendHour)
    .create();
  SpreadsheetApp.getActive().toast(
    'Daily reminders are on. They run around ' + settings.sendHour + ':00 each day.',
    'Maintenance', 8);
}

function removeDailyTrigger() {
  removeTriggers_();
  SpreadsheetApp.getActive().toast('Daily reminders are off.', 'Maintenance', 5);
}

function removeTriggers_() {
  ScriptApp.getProjectTriggers().forEach(function (t) {
    if (t.getHandlerFunction() === 'sendReminders') ScriptApp.deleteTrigger(t);
  });
}

/** Menu action: sends right away and reports what happened. */
function sendRemindersNow() {
  var count = sendReminders();
  SpreadsheetApp.getActive().toast(
    count ? 'Sent a reminder for ' + count + ' task(s).' : 'Nothing is due, so nothing was sent.',
    'Maintenance', 6);
}

/** Sets Last done to today for every selected row on the Checklist tab. */
function markSelectedDone() {
  var ss = SpreadsheetApp.getActive();
  var sheet = ss.getActiveSheet();
  if (sheet.getName() !== CHECKLIST_TAB) {
    SpreadsheetApp.getUi().alert('Select one or more task rows on the ' + CHECKLIST_TAB + ' tab first.');
    return;
  }
  var today = startOfDay_(new Date());
  var marked = [];
  var ranges = sheet.getActiveRangeList() ? sheet.getActiveRangeList().getRanges() : [sheet.getActiveRange()];
  ranges.forEach(function (range) {
    for (var r = range.getRow(); r < range.getRow() + range.getNumRows(); r++) {
      if (r < 2) continue;
      var task = sheet.getRange(r, COL_TASK).getValue();
      if (!task) continue;
      sheet.getRange(r, COL_LAST_DONE).setValue(today);
      marked.push(task);
    }
  });
  ss.toast(marked.length ? 'Marked done: ' + marked.join(', ') : 'No task rows selected.', 'Maintenance', 6);
}

/**
 * Finds tasks that are overdue or due within the lead time and sends them.
 * Returns the number of tasks included.
 */
function sendReminders() {
  var ss = SpreadsheetApp.getActive();
  var settings = readSettings_();
  var sheet = ss.getSheetByName(CHECKLIST_TAB);
  var lastRow = sheet.getLastRow();
  if (lastRow < 2) return 0;

  var rows = sheet.getRange(2, 1, lastRow - 1, COL_NOTES).getValues();
  var today = startOfDay_(new Date());
  var msPerDay = 24 * 60 * 60 * 1000;
  var due = [];

  rows.forEach(function (row) {
    var task = row[COL_TASK - 1];
    var lastDone = row[COL_LAST_DONE - 1];
    var every = Number(row[COL_EVERY - 1]);
    if (!task || !(lastDone instanceof Date) || !every) return;
    // Work the due date out here too, so the script does not depend on the sheet formulas.
    var nextDue = new Date(startOfDay_(lastDone).getTime() + every * msPerDay);
    var daysLeft = Math.round((nextDue.getTime() - today.getTime()) / msPerDay);
    if (daysLeft <= settings.leadDays) {
      due.push({
        task: String(task),
        category: String(row[COL_CATEGORY - 1] || ''),
        nextDue: nextDue,
        daysLeft: daysLeft,
        notes: String(row[COL_NOTES - 1] || '')
      });
    }
  });

  if (!due.length) return 0;
  due.sort(function (a, b) { return a.daysLeft - b.daysLeft; });

  var tz = ss.getSpreadsheetTimeZone();
  var overdue = due.filter(function (d) { return d.daysLeft < 0; }).length;
  var subject = 'Maintenance due: ' + due.length + ' task' + (due.length > 1 ? 's' : '') +
    (overdue ? ' (' + overdue + ' overdue)' : '');

  // Email
  var tableRows = due.map(function (d) {
    var color = d.daysLeft < 0 ? '#F4CCCC' : '#FFF2BF';
    return '<tr style="background:' + color + '">' +
      td_(d.task) + td_(d.category) +
      td_(Utilities.formatDate(d.nextDue, tz, 'EEE, MMM d')) +
      td_(when_(d.daysLeft)) + td_(d.notes) + '</tr>';
  }).join('');
  var html =
    '<p>These maintenance tasks are due:</p>' +
    '<table style="border-collapse:collapse;font-family:Arial,sans-serif;font-size:14px">' +
    '<tr style="background:#1F3864;color:#fff">' +
    th_('Task') + th_('Category') + th_('Due') + th_('Status') + th_('Notes') + '</tr>' +
    tableRows + '</table>' +
    '<p>When you finish a task, open the <a href="' + ss.getUrl() + '">checklist</a>, ' +
    'select its row and choose Maintenance &gt; Mark selected task done.</p>';
  var plain = due.map(function (d) { return '- ' + d.task + ' (' + when_(d.daysLeft) + ')'; }).join('\n') +
    '\n\nChecklist: ' + ss.getUrl();

  MailApp.sendEmail({
    to: settings.email,
    subject: subject,
    body: plain,
    htmlBody: html,
    name: 'Maintenance Checklist'
  });

  // Text message through the carrier's email-to-text address
  if (settings.sms) {
    var text = due.map(function (d) { return d.task + ' (' + when_(d.daysLeft) + ')'; }).join('; ');
    if (text.length > 140) text = text.substring(0, 137) + '...';
    MailApp.sendEmail(settings.sms, subject, text);
  }

  ss.getSheetByName(SETTINGS_TAB).getRange(CELL_LAST_SENT).setValue(new Date());
  return due.length;
}

function readSettings_() {
  var s = SpreadsheetApp.getActive().getSheetByName(SETTINGS_TAB);
  var email = String(s.getRange(CELL_EMAIL).getValue() || '').trim();
  if (!email) email = Session.getEffectiveUser().getEmail();
  var lead = Number(s.getRange(CELL_LEAD_DAYS).getValue());
  var hour = Number(s.getRange(CELL_SEND_HOUR).getValue());
  return {
    email: email,
    sms: String(s.getRange(CELL_SMS).getValue() || '').trim(),
    leadDays: isNaN(lead) ? 3 : lead,
    sendHour: (isNaN(hour) || hour < 0 || hour > 23) ? 7 : Math.floor(hour)
  };
}

function when_(daysLeft) {
  if (daysLeft < 0) return 'overdue ' + (-daysLeft) + ' day' + (daysLeft === -1 ? '' : 's');
  if (daysLeft === 0) return 'due today';
  return 'due in ' + daysLeft + ' day' + (daysLeft === 1 ? '' : 's');
}

function startOfDay_(d) {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate());
}

function td_(v) {
  return '<td style="padding:6px 10px;border:1px solid #ccc">' + escape_(v) + '</td>';
}

function th_(v) {
  return '<th style="padding:6px 10px;border:1px solid #ccc;text-align:left">' + v + '</th>';
}

function escape_(v) {
  return String(v).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}
