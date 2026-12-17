#!/usr/bin/env node
'use strict';

const assert = require('assert');
const {
  buildPlaybackPosition,
  buildRuntimePlaylist,
  moveVideoNext,
  wrapOverlayText,
  playbackHealth,
  writeEvent,
  validateYouTubeConfig,
  youtubeFingerprint,
  validateOutputSelection
} = require('../web/backend/server');

{
  const { displayTitle } = require('../web/backend/server');
  const source = require('fs').readFileSync(require.resolve('../web/frontend/app.js'), 'utf8');
  const start = source.indexOf('function cleanDisplayTitle(');
  const end = source.indexOf('\nfunction needsTitleSuggestion(', start);
  const cleanFrontend = require('vm').runInNewContext(`(${source.slice(start, end)})`);
  for (const [input, expected] of [
    ['2020-10-04 - October 4, 2020 - Love Beyond Fairness.mp4', 'October 4, 2020 - Love Beyond Fairness'],
    ['2020-10-04_Title.MP4.mp4', 'Title'],
    ['  Custom title.mp4  ', 'Custom title'],
    ['October 4, 2020 - Love Beyond Fairness.mp4', 'October 4, 2020 - Love Beyond Fairness'],
    ['Love in 2020-10-04.mp4', 'Love in 2020-10-04'],
    ['Faith.mp4 and life.mp4', 'Faith.mp4 and life']
  ]) {
    assert.strictEqual(displayTitle(input), expected);
    assert.strictEqual(cleanFrontend(input), expected);
  }
}

const runtimePlaylist = ['alpha.mp4', 'beta.mp4', 'gamma.mp4'];

{
  const source = require('fs').readFileSync(require.resolve('../web/frontend/app.js'), 'utf8');
  const load = (name, next) => require('vm').runInNewContext(
    source.slice(source.indexOf(`function ${name}(`), source.indexOf(`\nfunction ${next}(`)) + `\n${name}`
  );
  const playback = load('playbackPresentation', 'renderPlaybackOverview');
  const schedule = load('schedulePresentation', 'renderScheduleOverview');
  const active = { active: true, state: 'active', playbackHealth: { status: 'healthy' } };
  assert.strictEqual(playback(active, null, false).label, 'Encoder progressing');
  assert.strictEqual(playback(active, null, true).tone, 'unknown', 'lost connectivity cannot look healthy');
  assert.strictEqual(playback({ ...active, playbackHealth: { status: 'stalled' } }, null, false).tone, 'error');
  assert.strictEqual(playback({ active: true, state: 'active' }, null, false).tone, 'unknown',
    'an older backend cannot imply measured progress');
  const church = {
    next_action: { action: 'wait_for_kiosk_failover', at: null },
    components: { playback: { actual: 'inactive', intentional_pause: true },
      scheduling: { source: 'youtube', church_blocked: true } }
  };
  const inactive = { active: false, state: 'inactive' };
  assert.strictEqual(playback(inactive, church, false).label, 'Waiting for church to finish');
  assert.strictEqual(playback({ ...inactive, churchPauseScope: [1, ['broadcast']] }, church, false).label, 'Paused for church');
  assert.strictEqual(schedule({ scheduleSource: 'youtube' }, church).title, 'Wait for kiosk failover');
  const start = '2026-11-29T17:00:00Z';
  const scheduled = { ...church, next_action: { action: 'scheduled_start', at: start } };
  assert.strictEqual(schedule({ scheduleSource: 'youtube' }, scheduled,
    { fresh: true, events: [{ title: 'Sunday broadcast', start, eligible: true }] }).note, 'Sunday broadcast');
  church.components.scheduling.stale = true;
  assert.strictEqual(schedule({ scheduleSource: 'youtube', nextStart: start }, church).nextStart, null,
    'a stale broadcast must not be presented as a scheduled start');
  assert.strictEqual(schedule({ scheduleSource: 'weekly', nextStart: start }, null).nextStart, start,
    'weekly scheduling works without the diagnostics endpoint');
  assert.strictEqual(schedule(null, null).title, 'Scheduler status unavailable');
}

{
  const source = require('fs').readFileSync(require.resolve('../web/frontend/app.js'), 'utf8');
  const start = source.indexOf('function renderScheduleEvents()');
  const end = source.indexOf('\nconst ALL_DAYS', start);
  const element = { innerHTML: 'Previous weekly content' };
  const event = { name: 'Saved weekly event', days: ['Thu'], start: '09:00', stop: '10:00', streams: ['portrait'] };
  for (const [mode, events, expected] of [
    ['youtube', [], ''], ['youtube', [event], ''],
    ['weekly', [], 'No weekly events configured.'], ['weekly', [event], 'Saved weekly event']
  ]) {
    const savedEvents = JSON.stringify(events);
    require('vm').runInNewContext(source.slice(start, end) + '\nrenderScheduleEvents();', {
      activeScheduleSource: mode, scheduleData: { events },
      document: { getElementById: () => element }, esc: value => String(value)
    });
    assert(expected ? element.innerHTML.includes(expected) : element.innerHTML === '',
      'only the active weekly source should display its event list or empty notice');
    assert.strictEqual(JSON.stringify(events), savedEvents, 'rendering must preserve saved weekly events');
  }
}

function testDiagnosticsContract() {
  const { buildDiagnostics } = require('../web/backend/server');
  const now = 1800000000;
  const input = {
    mode: 'local', source: 'youtube', studioConfirmed: true, calendarRequired: true,
    flags: {}, sample: { at: now }, control: { current: { generation: 'fixture-generation' }, upcoming: [] },
    player: { active: true, state: 'active', activeStreams: { portrait: true, landscape: false },
      nowPlaying: '<title>', progress: { elapsed: 120, duration: 600 }, playbackHealth: { status: 'healthy', speed: 1, age: 0 } },
    youtube: { provider: 'yt-dlp', fresh: true, ageSeconds: 10, events: [], sync: { durationSeconds: 4 } },
    calendar: { ok: true, fetchedAt: now, windows: [{ start: now + 300 }] },
    state: { decision: { command: 'KEEP', observedAt: now }, controlStatus: { churchBlocked: false },
      owner: { events: [{ id: 'fixture', start: now - 100, liveStart: now - 100, end: now + 1000 }] } },
    probes: { observed_at: now, storage: { severity: 'ok', reason: 'Read succeeded' },
      auth: { severity: 'ok', reason: 'SAS expires later', mode: 'sas', days_remaining: 90 },
      resources: { severity: 'ok', reason: 'Available', uptime_seconds: 100, load_1m: 0.5, cpu_cores: 4,
        memory_available_mb: 2048, memory_total_mb: 4096, disk_total_bytes: 10737418240,
        disk_used_bytes: 1073741824, disk_available_bytes: 9663676416, disk_available_percent: 90 },
      services: Object.fromEntries(['scheduler.service', 'web-backend.service', 'caddy.service', 'youtube-sync.timer']
        .map(unit => [unit, { state: 'active', restarts: 0 }])) }
  };
  const clone = () => JSON.parse(JSON.stringify(input));
  const healthy = buildDiagnostics(input, now);
  assert.strictEqual(healthy.schema_version, 1);
  assert.strictEqual(healthy.severity, 'ok');
  assert.deepStrictEqual(healthy.components.playback.outputs, ['portrait']);
  assert.strictEqual(healthy.next_action.action, 'church_pause');
  assert.strictEqual(healthy.components.encoder.observed_at, new Date(now * 1000).toISOString());
  const delayed = clone();
  delayed.player = { active: false, state: 'inactive' };
  delete delayed.state.owner;
  delayed.state.decision.command = 'HOLD';
  const dueStart = new Date((now - 10800) * 1000).toISOString();
  delayed.youtube.events = [{ id: 'due', lifecycle: 'ready', eligible: true, start: dueStart }];
  assert.deepStrictEqual(buildDiagnostics(delayed, now).next_action, { action: 'scheduled_start', at: dueStart });
  const stopFixture = clone();
  stopFixture.state.stopTime = { scope: 'broadcast', defaultAt: now + 1000, maximumAt: now + 2000,
    effectiveAt: now + 200, overrideAt: now + 200, editable: true, requestId: 'applied' };
  stopFixture.stopRequest = { scope: 'broadcast', id: 'pending', stopAt: now + 400 };
  let override = buildDiagnostics(stopFixture, now);
  assert.strictEqual(override.components.scheduling.deadline_at, new Date((now + 200) * 1000).toISOString());
  assert.strictEqual(override.components.scheduling.stop_time.pending, true);
  assert.strictEqual(override.next_action.action, 'stop_at_deadline', 'earlier operator cutoff should precede church pause');
  stopFixture.state.stopTime.requestId = 'pending';
  override = buildDiagnostics(stopFixture, now);
  assert.strictEqual(override.components.scheduling.stop_time.pending, false);
  for (const value of Object.values(healthy.components)) {
    assert('observed_at' in value && 'stale' in value && 'age_seconds' in value);
  }
  let changed = clone();
  changed.player.active = false; changed.player.state = 'inactive';
  assert.strictEqual(buildDiagnostics(changed, now).components.playback.severity, 'error');
  changed.state.controlStatus.churchBlocked = true;
  assert.strictEqual(buildDiagnostics(changed, now).components.playback.severity, 'ok');
  assert.strictEqual(buildDiagnostics(changed, now).components.encoder.reason, 'Encoder intentionally stopped');
  assert.strictEqual(buildDiagnostics(changed, now).next_action.action, 'wait_for_kiosk_failover');
  changed = clone(); changed.flags.queueHold = true;
  assert.strictEqual(buildDiagnostics(changed, now).components.playback.severity, 'error',
    'streaming despite an intentional queue hold is an error');
  changed = clone(); changed.player.playbackHealth = { status: 'unknown', reason: 'telemetry reader unavailable' };
  assert.strictEqual(buildDiagnostics(changed, now).components.encoder.severity, 'unknown');
  changed = clone(); changed.player.playbackHealth.status = 'stalled';
  changed.sample.at = now - 30;
  assert.strictEqual(buildDiagnostics(changed, now).components.encoder.severity, 'error');
  changed = clone(); changed.probes.observed_at = now - 121;
  assert.strictEqual(buildDiagnostics(changed, now).components.storage.stale, true);
  changed = clone(); changed.studioConfirmed = false;
  assert.strictEqual(buildDiagnostics(changed, now).components.scheduling.severity, 'warn');
  changed = clone(); changed.calendar.fetchedAt = now - 181;
  assert.strictEqual(buildDiagnostics(changed, now).components.scheduling.severity, 'unknown');
  changed = clone(); changed.calendar.fetchedAt = now + 10;
  assert.strictEqual(buildDiagnostics(changed, now).components.scheduling.severity, 'unknown');
  changed = clone(); changed.state.decision.observedAt = now - 91;
  assert.strictEqual(buildDiagnostics(changed, now).components.scheduling.severity, 'unknown');
  changed = clone(); changed.mode = 'azure'; changed.source = 'weekly';
  changed.weekly = { expected: 'stopped', reason: 'Outside weekly schedule', observedAt: now };
  changed.player = { active: false, state: 'inactive', playbackHealth: { status: 'stopped' } };
  assert.strictEqual(buildDiagnostics(changed, now).components.playback.severity, 'ok');
  assert.strictEqual(buildDiagnostics(changed, now).components.scheduling.calendar_required, false);
  assert.strictEqual(buildDiagnostics(changed, now).next_action.action, 'wait_for_weekly_window');
  changed = clone(); changed.probes.auth.sas = 'never-export'; changed.probes.services['extra.service'] = { state: 'private' };
  assert(!JSON.stringify(buildDiagnostics(changed, now)).includes('never-export'));
  assert(!JSON.stringify(buildDiagnostics(changed, now)).includes('extra.service'));
  changed = clone(); changed.probes.observed_at = now + 10;
  assert.strictEqual(buildDiagnostics(changed, now).components.storage.severity, 'unknown');
  changed = clone(); changed.flags.manualStop = true; changed.player.active = false; changed.player.state = 'inactive';
  assert.strictEqual(buildDiagnostics(changed, now).components.playback.severity, 'ok');
  assert.strictEqual(buildDiagnostics(changed, now).next_action.action, 'wait_for_operator_release');
  changed = clone();
  changed.recordingStorage = {
    config: { id: 'backup', source: 'blob', primary: { id: 'main', source: 'local' },
      backups: [{ id: 'backup', source: 'blob' }], failedOverAt: now - 60 }
  };
  assert.strictEqual(buildDiagnostics(changed, now).components.storage_failover.severity, 'warn');
  assert.strictEqual(buildDiagnostics(changed, now).components.storage_failover.active_source, 'blob');
  changed.recordingStorage.outage = { id: 'backup', observedAt: now - 10 };
  assert.strictEqual(buildDiagnostics(changed, now).components.storage_failover.severity, 'error');
  changed.state.controlStatus.churchBlocked = true;
  assert.strictEqual(buildDiagnostics(changed, now).components.storage_failover.severity, 'ok');
  assert.strictEqual(input.player.active, true, 'diagnostics must not mutate player inputs');
  const source = require('fs').readFileSync(require.resolve('../web/frontend/app.js'), 'utf8');
  const start = source.indexOf('function diagnosticValue(');
  const end = source.indexOf('\nasync function loadDiagnostics(', start);
  const elements = new Map();
  const element = id => {
    if (!elements.has(id)) elements.set(id, {
      textContent: '', innerHTML: '', querySelectorAll: () => [{ dataset: { component: 'encoder' } }]
    });
    return elements.get(id);
  };
  const context = {
    document: { getElementById: element }, fmtDate: value => value, fmtDuration: value => String(value),
    esc: value => String(value).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;')
  };
  const renderingFixture = JSON.parse(JSON.stringify(healthy));
  renderingFixture.components.encoder.reason = '<title>';
  require('vm').runInNewContext(source.slice(start, end) + '\nrenderDiagnostics(' + JSON.stringify(renderingFixture) + ');', context);
  const serviceHtml = element('health-grid').innerHTML;
  assert(serviceHtml.includes('data-component="encoder" open'));
  assert(serviceHtml.includes('&lt;title>'));
  assert(!serviceHtml.includes('<title>'));
  assert(serviceHtml.includes('data-component="streamer.service"'));
  assert(serviceHtml.includes('data-component="scheduler.service"'));
  assert(!serviceHtml.includes('data-component="services"'), 'control services must not have a duplicate summary');
  assert(!serviceHtml.includes('data-component="storage"'));
  assert(!serviceHtml.includes('data-component="resources"'));
  assert(!serviceHtml.includes('current title') && !serviceHtml.includes('elapsed seconds'),
    'title and playback position belong to the player, not duplicate health rows');
  assert(element('system-stats').innerHTML.includes('data-component="resources"'));
  assert(element('system-stats').innerHTML.includes('2048 / 4096 MB'));
  assert(element('storage-stats').innerHTML.includes('data-component="storage"'));
  assert(element('storage-stats').innerHTML.includes('data-component="auth"'));
  assert(!element('storage-stats').innerHTML.includes('data-component="interstitials"'),
    'hosts without interstitial storage must not show a failure');
  changed = clone();
  changed.interstitialMountConfigured = true;
  assert.strictEqual(buildDiagnostics(changed, now).components.interstitials.stale, true);
  changed.probes.interstitials = { severity: 'warn', reason: 'Interstitial mount is absent',
    mount_point: '/mnt/interstitials', mount: { mounted: false, required: true }, sas: 'never-export' };
  const missingMount = buildDiagnostics(changed, now);
  assert.strictEqual(missingMount.components.storage.severity, 'ok');
  assert.strictEqual(missingMount.components.interstitials.severity, 'warn');
  assert(!JSON.stringify(missingMount).includes('never-export'));
  require('vm').runInNewContext(source.slice(start, end) + '\nrenderDiagnostics(' + JSON.stringify(missingMount) + ');', context);
  assert(element('storage-stats').innerHTML.includes('Interstitial storage · warn: Interstitial mount is absent'));
  assert(element('storage-stats').innerHTML.includes('/mnt/interstitials'));
  assert(!source.includes("api('/api/health')"));
  assert(!source.includes("api('/api/system')"));
  assert(!source.includes("api('/api/storage')"));
  changed = clone(); changed.player.active = false; changed.player.state = 'inactive';
  changed.state.controlStatus.churchBlocked = true;
  const stopped = buildDiagnostics(changed, now);
  require('vm').runInNewContext(source.slice(start, end) + '\nrenderDiagnostics(' + JSON.stringify(stopped) + ');', context);
  assert(element('health-grid').innerHTML.includes('Streamer · ok: Waiting for church to finish'));
  changed = clone(); changed.player.playbackHealth.status = 'stalled';
  const stalled = buildDiagnostics(changed, now);
  require('vm').runInNewContext(source.slice(start, end) + '\nrenderDiagnostics(' + JSON.stringify(stalled) + ');', context);
  assert(element('health-grid').innerHTML.includes('Streamer · error: Encoder stalled'),
    'an active process must not mask a failed encoder');
  changed = clone(); changed.probes.observed_at = now - 121;
  const stale = buildDiagnostics(changed, now);
  require('vm').runInNewContext(source.slice(start, end) + '\nrenderDiagnostics(' + JSON.stringify(stale) + ');', context);
  assert(element('health-grid').innerHTML.includes('caddy · unknown: Service observation stale'));
  stale.components.auth.mode = 'not_applicable';
  require('vm').runInNewContext(source.slice(start, end) + '\nrenderDiagnostics(' + JSON.stringify(stale) + ');', context);
  assert(element('storage-stats').innerHTML.includes('data-component="auth"'),
    'stale not-applicable auth cannot silently hide uncertainty');
}

testDiagnosticsContract();

assert.deepStrictEqual(
  buildPlaybackPosition(
    true,
    runtimePlaylist,
    { index: 99, file: '/old/order/stale.mp4' },
    { file: '/mnt/blobfuse2/beta.mp4' }
  ),
  { nowPlaying: 'beta.mp4', upNext: ['gamma.mp4', 'alpha.mp4'] },
  'active playback must trust NOW_FILE instead of a stale bookmark'
);

assert.deepStrictEqual(
  buildPlaybackPosition(
    true,
    runtimePlaylist,
    { index: 0, file: '/mnt/blobfuse2/alpha.mp4' },
    { file: '/mnt/blobfuse2/gamma.mp4' }
  ),
  { nowPlaying: 'gamma.mp4', upNext: ['alpha.mp4', 'beta.mp4'] },
  'up-next must wrap using the running streamer playlist'
);

assert.deepStrictEqual(
  buildPlaybackPosition(
    false,
    ['new.mp4', 'beta.mp4', 'gamma.mp4'],
    { index: 0, file: '/mnt/blobfuse2/beta.mp4' },
    null
  ),
  { nowPlaying: null, upNext: ['gamma.mp4', 'new.mp4', 'beta.mp4'] },
  'stopped playback must relocate a bookmark by filename when its index is stale'
);

assert.deepStrictEqual(
  buildRuntimePlaylist(
    ['alpha.mp4', 'beta.mp4', 'gamma.mp4', 'delta.mp4'],
    'gamma.mp4'
  ),
  ['gamma.mp4', 'delta.mp4', 'alpha.mp4', 'beta.mp4'],
  'a saved active playlist must rotate around the current video'
);

assert.deepStrictEqual(
  buildRuntimePlaylist(['alpha.mp4', 'beta.mp4'], 'current-disabled.mp4'),
  ['alpha.mp4', 'beta.mp4'],
  'a disabled current video must finish once without remaining in the future queue'
);

assert.deepStrictEqual(
  moveVideoNext(
    [
      { file: 'alpha.mp4', enabled: true },
      { file: 'beta.mp4', enabled: true },
      { file: 'gamma.mp4', enabled: false }
    ],
    'gamma.mp4',
    'alpha.mp4'
  ),
  [
    { file: 'alpha.mp4', enabled: true },
    { file: 'gamma.mp4', enabled: true },
    { file: 'beta.mp4', enabled: true }
  ],
  'Play Next must enable and move the selected video after the current video'
);

assert.deepStrictEqual(
  moveVideoNext(
    [
      { file: 'alpha.mp4', enabled: true },
      { file: 'current.mp4', enabled: false },
      { file: 'target.mp4', enabled: false }
    ],
    'target.mp4',
    'current.mp4'
  ),
  [
    { file: 'target.mp4', enabled: true },
    { file: 'alpha.mp4', enabled: true },
    { file: 'current.mp4', enabled: false }
  ],
  'Play Next must lead the saved queue when the current video is disabled'
);

assert.strictEqual(
  wrapOverlayText('Up Next: A title that needs to wrap cleanly', 22),
  'Up Next: A title that\nneeds to wrap cleanly',
  'overlay text must wrap near its midpoint using the streamer line limits'
);
const longPortraitTitle = 'January 4, 2025 - Repentance is the Beginning, Middle, and End to a Christian Way of Life';
const portraitLines = wrapOverlayText(longPortraitTitle, 40, 3).split('\n');
assert.strictEqual(portraitLines.length, 3);
assert.strictEqual(portraitLines.join(' '), longPortraitTitle);
assert(Math.max(...portraitLines.map(line => line.length)) < 40);
assert.strictEqual(wrapOverlayText('A concise sermon title', 40, 3), 'A concise sermon title');
assert.strictEqual(wrapOverlayText('February 16, 2025 - The Parable of the Prodigal Son', 40, 3).split('\n').length, 2);
assert.deepStrictEqual(wrapOverlayText('X'.repeat(90), 40, 3).split('\n'), Array(3).fill('X'.repeat(30)));

function loadBackend(dependencies) {
  const fs = require('fs');
  const vm = require('vm');
  let handler;
  vm.runInNewContext(fs.readFileSync(require.resolve('../web/backend/server'), 'utf8'), {
    require(name) {
      if (name === 'http') return { createServer(callback) { handler = callback; return {}; } };
      if (name === './config.json') return { port: 8080, prefixFile: '/etc/yt/nameprefix' };
      return dependencies[name] || require(name);
    },
    module: { exports: {} },
    __dirname: require('path').dirname(require.resolve('../web/backend/server')),
    process: dependencies.process || process,
    console,
    Buffer,
    setInterval: dependencies.setInterval || setInterval,
    clearInterval: dependencies.clearInterval || clearInterval
  });
  return handler;
}

async function invokeRoute(handler, method, url, body) {
  const req = new (require('events').EventEmitter)();
  Object.assign(req, { method, url, headers: body === undefined ? {} : { 'content-type': 'application/json' } });
  const response = {};
  const pending = handler(req, {
    writeHead(status) { response.status = status; },
    end(data) { response.body = JSON.parse(data); }
  });
  if (body !== undefined) {
    req.emit('data', Buffer.from(JSON.stringify(body)));
    req.emit('end');
  }
  await pending;
  return response;
}

async function testInterstitialSettings() {
  const configFile = '/etc/yt/interstitials.json';
  const files = new Map();
  const available = [{ name: '01-canopy', profiles: ['landscape', 'portrait'] },
    { name: '02-baptism-wide', profiles: ['portrait'] }];
  let listingError = null;
  const handler = loadBackend({
    fs: {
      readFileSync(file) { if (!files.has(file)) throw new Error('Missing'); return files.get(file); },
      writeFileSync(file, content) { files.set(file, content); },
      renameSync(source, dest) { files.set(dest, files.get(source)); files.delete(source); }
    },
    child_process: {
      execFile(command, args, options, callback) {
        assert.strictEqual(command, 'python3');
        assert.deepStrictEqual(Array.from(args), ['/usr/local/bin/streamer-control.py', 'interstitial-library']);
        assert(options.timeout > 0);
        callback(listingError, JSON.stringify(available));
      }
    }
  });
  const get = () => invokeRoute(handler, 'GET', '/api/interstitials');
  const save = body => invokeRoute(handler, 'PUT', '/api/interstitials', body);
  assert.deepStrictEqual((await get()).body, { enabled: false, intervalMinutes: 60, clips: [], available });
  const settings = { enabled: true, intervalMinutes: 45, clips: ['02-baptism-wide', '01-canopy'] };
  assert.deepStrictEqual(await save(settings), { status: 200, body: settings });
  assert.strictEqual(files.size, 1, 'Only the separate interstitial settings file should be written');
  for (const invalid of [{ intervalMinutes: 0 }, { intervalMinutes: 1.5 }, { intervalMinutes: 1441 },
    { enabled: 'true' }, { clips: [] }, { clips: ['../recordings'] }, { clips: ['a', 'a'] }]) {
    assert.strictEqual((await save({ ...settings, ...invalid })).status, 400);
    assert.deepStrictEqual(JSON.parse(files.get(configFile)), settings);
  }
  assert.deepStrictEqual((await get()).body, { ...settings, available });
  listingError = new Error('Mount unavailable');
  assert.deepStrictEqual((await get()).body, { ...settings, available: null });
}

async function testLiveStopTimeRoute() {
  const now = Math.floor(Date.now() / 1000);
  const ownerFile = '/run/streamer-youtube-owner.json';
  const requestFile = '/run/streamer-youtube-stop-time.json';
  const state = {
    decision: { observedAt: now }, owner: { events: [{ id: 'live' }] },
    stopTime: { scope: 'current-owner', defaultAt: now + 300, maximumAt: now + 900,
      effectiveAt: now + 300, editable: true }
  };
  const schedule = JSON.stringify({ scheduleSource: 'youtube', youtube: { provider: 'yt-dlp' } });
  const files = new Map([
    ['/etc/yt/mode', 'local'], ['/etc/yt/schedule.json', schedule],
    ['/etc/yt/youtube-local.json', '{"rolloverEnabled":true}']
  ]);
  let active = true;
  const handler = loadBackend({
    fs: {
      existsSync: file => files.has(file),
      readFileSync(file) { if (!files.has(file)) throw new Error('Missing'); return files.get(file); },
      writeFileSync(file, content) { files.set(file, content); },
      renameSync(source, dest) { files.set(dest, files.get(source)); files.delete(source); }
    },
    child_process: {
      execFileSync(command, args) {
        assert.strictEqual(command, 'systemctl');
        assert.deepStrictEqual(Array.from(args), ['is-active', '--quiet', 'streamer.service']);
        if (!active) throw new Error('Streamer stopped');
      }
    }
  });
  const apply = (stopAt, scope = state.stopTime.scope) => {
    files.set(ownerFile, JSON.stringify(state));
    return invokeRoute(handler, 'PUT', '/api/streamer/stop-time', { scope, stopAt });
  };
  assert.strictEqual((await apply(now + 600, 'old-owner')).status, 409);
  assert.strictEqual((await apply(now + 1000)).status, 400);
  assert.strictEqual((await apply(now - 1)).status, 400);
  active = false;
  assert.strictEqual((await apply(now + 600)).status, 409);
  active = true;
  state.decision.observedAt -= 90;
  assert.strictEqual((await apply(now + 600)).status, 409);
  assert(!files.has(requestFile));
  state.decision.observedAt = now;
  assert.strictEqual((await apply(now + 600)).status, 202);
  const pending = JSON.parse(files.get(requestFile));
  assert.strictEqual(pending.scope, state.stopTime.scope);
  assert.strictEqual(pending.stopAt, now + 600);
  assert(pending.id);
  assert.strictEqual(files.get('/etc/yt/schedule.json'), schedule);
  state.stopTime.defaultAt = now - 1;
  assert.strictEqual((await apply(null)).status, 409);
  assert.strictEqual(JSON.parse(files.get(requestFile)).id, pending.id);
  state.stopTime.defaultAt = now + 300;
  assert.strictEqual((await apply(null)).status, 202);
  assert.strictEqual(JSON.parse(files.get(requestFile)).stopAt, null);
}

async function testDeploymentVersion() {
  const fs = require('fs');
  const vm = require('vm');
  const source = fs.readFileSync(require.resolve('../web/frontend/app.js'), 'utf8');
  const label = vm.runInNewContext(source.slice(source.indexOf('function deploymentLabel('),
    source.indexOf('async function loadInfo(')) + '\ndeploymentLabel');
  let modified = true;
  let tagged = false;
  let gitAvailable = true;
  const handler = loadBackend({
    process: { env: { PATH: '/usr/bin' } },
    os: { homedir: () => '/root', hostname: () => 'fixture' },
    fs: { existsSync: () => false, readFileSync(file) {
      if (file === '/etc/yt/mode') return 'local';
      throw new Error('No installed configuration');
    } },
    child_process: {
      execFileSync(command, args, options) {
        assert.strictEqual(command, 'git');
        assert.strictEqual(options.cwd, '/opt/yt');
        if (options.env.HOME !== '/root') throw new Error('Git cannot load the service account config');
        if (!gitAvailable) throw new Error('Git lookup failed');
        if (args.includes('--short')) return Buffer.from('abc1234\n');
        if (args.includes('--abbrev-ref')) return Buffer.from(tagged ? 'HEAD\n' : 'beta\n');
        if (args.includes('--exact-match') && tagged) return Buffer.from('v2.0.0\n');
        if (args.includes('status')) return Buffer.from(modified ? ' M web/frontend/app.js\n' : '');
        throw new Error('No exact tag');
      }
    }
  });
  const info = async () => {
    const response = await invokeRoute(handler, 'GET', '/api/info');
    assert.strictEqual(response.status, 200);
    return response.body;
  };
  assert.strictEqual(label(await info()), 'beta @ abc1234 (locally modified)');
  modified = false;
  assert.strictEqual(label(await info()), 'beta @ abc1234');
  tagged = true;
  assert.strictEqual(label(await info()), 'v2.0.0 @ abc1234');
  gitAvailable = false;
  assert.strictEqual(label(await info()), 'Version unavailable');
}

async function testSkipRoute(active, writeFails) {
  const writes = [];
  const renames = [];
  const fakeFs = {
    readFileSync() { throw new Error('No installed configuration'); },
    writeFileSync(file, content) {
      if (writeFails) throw new Error('Permission denied');
      writes.push({ file, content });
    },
    renameSync(from, to) { renames.push({ from, to }); }
  };
  const dependencies = {
    fs: fakeFs,
    child_process: {
      execFile() { throw new Error('Skip must not kill unrelated processes'); },
      execFileSync() {
        if (!active) throw new Error('Inactive service');
      }
    }
  };
  const response = await invokeRoute(loadBackend(dependencies), 'POST', '/api/streamer/skip');
  assert.strictEqual(response.status, !active ? 409 : writeFails ? 500 : 200);
  if (active && !writeFails) {
    assert.deepStrictEqual(response.body, { ok: true });
    assert.strictEqual(writes.length, 1);
    assert.strictEqual(writes[0].content, '');
    assert.deepStrictEqual(renames, [{
      from: writes[0].file,
      to: '/run/streamer-skip'
    }]);
  } else {
    assert.strictEqual(renames.length, 0);
    assert.strictEqual(typeof response.body.error, 'string');
  }
}

async function testUpdateResult(error, stdout) {
  const handler = loadBackend({
    fs: { readFileSync() { throw new Error('No installed configuration'); } },
    child_process: {
      execFile(command, args, options, callback) {
        assert.strictEqual(command, '/usr/local/bin/yt-update.sh');
        callback(error, stdout, error ? 'fatal: fetch failed' : '');
      }
    }
  });
  const response = await invokeRoute(handler, 'POST', '/api/update', { branch: 'main' });
  assert.strictEqual(response.status, error ? 500 : 200);
  assert.strictEqual(response.body.ok, error ? undefined : true);
  if (error) assert.strictEqual(response.body.error, 'Update failed');
}

async function testLocalPlaylistSave() {
  let generatorArgs;
  const handler = loadBackend({
    fs: {
      readFileSync(file) {
        if (file === '/etc/yt/mode') return 'local';
        if (file === '/etc/yt/local.conf') return 'VIDEO_DIR=/mnt/sermons';
        throw new Error('No installed configuration');
      },
      readdirSync(directory) {
        assert.strictEqual(directory, '/mnt/sermons');
        return ['sermon.mp4'];
      },
      existsSync: () => false,
      writeFileSync() {},
      renameSync() {}
    },
    child_process: {
      execFileSync(command, args) {
        if (command === '/usr/local/bin/generate-playlist.sh') {
          generatorArgs = Array.from(args);
          return '';
        }
        throw new Error('Streamer is stopped');
      }
    }
  });
  const response = await invokeRoute(handler, 'PUT', '/api/videos', {
    videos: [{ file: 'sermon.mp4', enabled: true }]
  });
  assert.strictEqual(response.status, 200);
  assert.deepStrictEqual(generatorArgs, ['/mnt/sermons', '/etc/yt/playlist.txt', '/etc/yt/playlist-config.json']);
}

async function testStorageRoutesScopePlaylistToSelectedLibrary() {
  const file = '/etc/yt/recording-storage.json';
  const id = 'a'.repeat(64);
  const config = { id, source: 'local', directory: '/mnt/usb/recordings', mount: '/mnt/usb', fsType: 'ext4', mountSource: '/dev/sdb1',
    localDirectory: '/mnt/usb/recordings', blobDirectory: '/mnt/yt-blob' };
  const files = new Map([
    ['/etc/yt/mode', 'local'], [file, JSON.stringify(config)],
    ['/proc/self/mountinfo', '10 1 8:1 / / rw - ext4 /dev/sda1 rw\n11 10 8:2 / /mnt/usb rw - ext4 /dev/sdb1 rw\n'],
    ['/etc/yt/playlist-config.json', '{"videos":[{"file":"same.mp4","title":"Blob title"}]}']
  ]);
  const calls = [];
  const handler = loadBackend({
    fs: {
      existsSync: name => files.has(name),
      readFileSync(name) { if (!files.has(name)) throw new Error('Missing'); return files.get(name); },
      readdirSync(name) { assert.strictEqual(name, config.directory); return ['same.mp4']; },
      realpathSync: name => name, statSync: () => ({ isDirectory: () => true }),
      writeFileSync(name, value) { files.set(name, value); },
      renameSync(from, to) { files.set(to, files.get(from)); files.delete(from); }
    },
    child_process: {
      execFileSync(command, args) {
        calls.push([command, Array.from(args)]);
        if (command === 'python3' && args[1] === 'storage-list') return '["2025/same.mp4","2026/same.mp4"]';
        return command === 'python3' ? JSON.stringify(config) : '';
      }
    }
  });
  const get = url => invokeRoute(handler, 'GET', url);
  const list = await get('/api/videos');
  assert.strictEqual(list.body.storageId, id);
  assert.strictEqual(list.body.videos[0].title, '', 'the active library must not inherit a matching Blob basename');
  const save = storageId => invokeRoute(handler, 'PUT', '/api/videos',
    { storageId, videos: [{ file: 'same.mp4', title: 'Local title' }], applyToLive: false });
  assert.strictEqual((await save('legacy')).status, 409);
  assert.strictEqual((await save(id)).status, 200);
  assert.strictEqual((await get('/api/videos')).body.videos[0].title, 'Local title');
  assert(files.get('/etc/yt/playlist-config.json').includes('Blob title'));
  assert(calls.some(([command, args]) => command.endsWith('generate-playlist.sh') &&
    args[1] === `/etc/yt/recording-libraries/${id}/playlist.txt`));
  assert.strictEqual((await get('/api/recording-storage')).body.directory, config.directory);
  const change = await invokeRoute(handler, 'POST', '/api/recording-storage',
    { storageId: id, source: 'local', localDirectory: config.directory,
      localBackups: ['/mnt/disk2/sermons', '/mnt/disk3/sermons'], blobBackup: true, includeSubdirectories: true });
  assert.strictEqual(change.status, 200);
  const selectCall = calls.find(([command, args]) => command === 'python3' && args.includes('storage-select'));
  assert.deepStrictEqual(selectCall[1].slice(-4), [
    '--backup-directory=/mnt/disk2/sermons', '--backup-directory=/mnt/disk3/sermons', '--blob-backup',
    '--include-subdirectories'
  ]);
  files.set(file, JSON.stringify({ ...config, includeSubdirectories: true }));
  const recursive = (await get('/api/videos')).body;
  assert.strictEqual(recursive.storageId, `${id}:recursive`);
  assert.deepStrictEqual(recursive.videos.map(video => video.file), ['2025/same.mp4', '2026/same.mp4']);
  assert.strictEqual((await save(id)).status, 409, 'an edit from the old scan scope must be rejected');
  const nested = await invokeRoute(handler, 'PUT', '/api/videos', {
    storageId: recursive.storageId, applyToLive: false,
    videos: [{ file: '2026/same.mp4', title: 'Recent' }, { file: '2025/same.mp4', title: 'Earlier' }]
  });
  assert.strictEqual(nested.status, 200);
  assert.deepStrictEqual((await get('/api/videos')).body.videos.map(video => video.title), ['Recent', 'Earlier']);
  assert(calls.some(([command, args]) => command.endsWith('generate-playlist.sh') && args[0] === '--recursive'));
  files.set('/run/streamer-control-state.json', JSON.stringify({
    version: 1, session: 'session-one', revision: 3, ownerPid: 4242, ownerStart: '777',
    videoDir: config.directory, current: { file: `${config.directory}/2025/same.mp4` },
    upcoming: [{ file: `${config.directory}/2026/same.mp4`, ordinary: true }], actions: []
  }));
  const stat = Array(20).fill('0');
  stat[0] = 'S';
  stat[19] = '777';
  files.set('/proc/4242/stat', `4242 (bash) ${stat.join(' ')}`);
  const queue = await get('/api/streamer/queue');
  assert.strictEqual(queue.body.items[0].file, '2026/same.mp4');
  const queueNext = file => invokeRoute(handler, 'POST', '/api/streamer/queue',
    { id: 'command-1', operation: 'next', session: 'session-one', revision: 3, file });
  assert.strictEqual((await queueNext('2025/same.mp4')).status, 409);
  assert.strictEqual((await queueNext('2026/same.mp4')).status, 202);
  files.set('/proc/self/mountinfo', '10 1 8:1 / / rw - ext4 /dev/sda1 rw\n');
  assert.strictEqual((await get('/api/videos')).status, 409, 'an unplugged drive is not an empty library');
  assert.strictEqual((await save(id)).status, 409);
}

async function testStorageBackupFormKeepsOrderAndRequiresAnExplicitSave() {
  const source = require('fs').readFileSync(require.resolve('../web/frontend/app.js'), 'utf8');
  const start = source.indexOf("recordingStorageForm.addEventListener('submit'");
  const end = source.indexOf("recordingBackups.addEventListener('input'", start);
  let submit;
  const sent = [];
  const backups = { value: '/mnt/usb/sermons\n\n/mnt/archive', setCustomValidity(value) { this.error = value; }, reportValidity() {} };
  const form = { elements: { source: { value: 'local' } }, addEventListener(_, handler) { submit = handler; } };
  require('vm').runInNewContext(source.slice(start, end), {
    recordingStorageForm: form, recordingStorage: { storageId: 'legacy' }, savingRecordingStorage: false,
    lastStreamerSnapshot: { state: 'inactive' }, playbackUnavailable: false,
    recordingLocalPath: { value: '/mnt/videos' }, recordingBackups: backups, recordingBlobBackup: { checked: true },
    recordingSubdirectories: { checked: true },
    recordingStorageStatus: { focus() {} }, renderRecordingStorageControls() {}, setRecordingStorage() {},
    reloadRecordingPlaylist() {}, refreshStreamerStatus() {}, loadDiagnostics() {}, showStatus() {},
    api(url, opts) { sent.push({ url, body: JSON.parse(opts.body) }); }
  });
  assert.strictEqual(sent.length, 0);
  await submit({ preventDefault() {} });
  assert.deepStrictEqual(sent[0], { url: '/api/recording-storage', body: {
    source: 'local', localDirectory: '/mnt/videos', storageId: 'legacy',
    localBackups: ['/mnt/usb/sermons', '/mnt/archive'], blobBackup: true, includeSubdirectories: true
  } });
  backups.value += '\n/mnt/backup3\n/mnt/backup4';
  await submit({ preventDefault() {} });
  assert.strictEqual(sent.length, 1, 'too many backup paths must not be submitted');
  assert(backups.error.includes('three'));
}

async function testYouTubeScheduleRoutes() {
  const settings = {
    channelId: 'UC-test',
    rules: [{ title: 'Sermons & Speakers', profile: 'landscape', durationSeconds: 28800 }]
  };
  assert.deepStrictEqual(validateYouTubeConfig(settings), { ...settings, provider: 'api', manualStudioChecks: false });
  const publicSettings = { ...settings, channelId: 'UCIoY39bECYNuUTUT1PZMT2w', provider: 'yt-dlp', manualStudioChecks: false };
  assert.strictEqual(validateYouTubeConfig(publicSettings, false).provider, 'yt-dlp');
  assert.throws(() => validateYouTubeConfig(publicSettings), /Confirm/);
  assert.throws(() => validateYouTubeConfig({ ...publicSettings, channelId: 'not-a-channel' }, false), /channel ID/);
  assert.throws(() => validateYouTubeConfig({ ...settings, provider: 'unknown' }), /method/);
  assert.throws(() => validateYouTubeConfig({ ...settings, rules: [...settings.rules, { ...settings.rules[0], title: '  sermons   & speakers ' }] }), /Duplicate/);
  assert.throws(() => validateYouTubeConfig({ ...settings, rules: [{ ...settings.rules[0], durationSeconds: true }] }), /duration/);
  const schedule = { timezone: 'UTC', events: [{ name: 'Weekly' }], stream: { shuffle: true } };
  const files = new Map([
    ['/etc/yt/mode', 'local'],
    ['/etc/yt/schedule.json', JSON.stringify(schedule)],
    ['/etc/yt/secrets/youtube-oauth.json', 'private-fixture'],
    ['/etc/yt/secrets/youtube-stream-key', 'private-main-key'],
    ['/etc/yt/secrets/youtube-stream-key-portrait', 'private-portrait-key']
  ]);
  let serviceState = 'inactive';
  const handler = loadBackend({
    fs: {
      readFileSync(file) {
        if (!files.has(file)) throw new Error('Missing');
        return files.get(file);
      },
      writeFileSync(file, data) { files.set(file, data); },
      renameSync(from, to) { files.set(to, files.get(from)); files.delete(from); },
      unlinkSync(file) { files.delete(file); },
      existsSync(file) { return files.has(file); }
    },
    child_process: {
      execFile(command, args, options, callback) {
        assert.strictEqual(command, 'systemctl', 'Local saves must not invoke Azure');
        if (args[0] === 'show') {
          callback(null, `ActiveState=${serviceState}\nActiveEnterTimestamp=\n`);
          return;
        }
        assert.deepStrictEqual(Array.from(args), ['start', '--no-block', 'youtube-sync.service']);
        callback(null);
      },
      execFileSync() { return serviceState; }
    }
  });
  const result = await invokeRoute(handler, 'PUT', '/api/schedule', { scheduleSource: 'youtube', youtube: settings });
  assert.strictEqual(result.status, 200);
  const saved = JSON.parse(files.get('/etc/yt/schedule.json'));
  assert.deepStrictEqual(saved.events, schedule.events);
  assert.deepStrictEqual(saved.stream, schedule.stream);
  assert.strictEqual(saved.scheduleSource, 'youtube');
  serviceState = 'active';
  const switching = await invokeRoute(handler, 'PUT', '/api/schedule', { scheduleSource: 'weekly' });
  assert.strictEqual(switching.status, 409);
  serviceState = 'inactive';
  const invalid = await invokeRoute(handler, 'PUT', '/api/schedule', { youtube: { ...settings, rules: [] } });
  assert.strictEqual(invalid.status, 400);
  const now = Date.now() / 1000;
  files.set('/etc/yt/youtube-schedule.json', JSON.stringify({
    fingerprint: youtubeFingerprint(saved), channelId: 'UC-test', fetchedAt: now,
    keyFingerprint: require('crypto').createHash('sha256').update(JSON.stringify({ landscape: 'private-main-key', portrait: 'private-portrait-key' })).digest('hex'),
    events: [{ id: 'broadcast-one', title: '<show>', profile: 'landscape', start: now + 60, end: now + 28800, errors: [], status: 'ready' }]
  }));
  const preview = await invokeRoute(handler, 'GET', '/api/schedule/youtube');
  assert.strictEqual(preview.status, 200);
  assert.strictEqual(preview.body.fresh, true);
  assert.strictEqual(preview.body.events[0].eligible, true);
  const delayed = JSON.parse(files.get('/etc/yt/youtube-schedule.json'));
  delayed.events[0].start = now - 10800;
  files.set('/etc/yt/youtube-schedule.json', JSON.stringify(delayed));
  assert.strictEqual((await invokeRoute(handler, 'GET', '/api/schedule/youtube')).body.events[0].eligible, true);
  const expired = { ...delayed, events: [{ ...delayed.events[0], end: now - 1 }] };
  files.set('/etc/yt/youtube-schedule.json', JSON.stringify(expired));
  assert.strictEqual((await invokeRoute(handler, 'GET', '/api/schedule/youtube')).body.events[0].eligible, false);
  files.set('/etc/yt/youtube-schedule.json', JSON.stringify(delayed));
  const diagnosticRoute = await invokeRoute(handler, 'GET', '/api/streamer/diagnostics');
  assert.strictEqual(diagnosticRoute.status, 200);
  assert.strictEqual(diagnosticRoute.body.schema_version, 1);
  assert.strictEqual(diagnosticRoute.body.components.storage.severity, 'unknown',
    'the endpoint must not initiate a slow filesystem probe per request');
  assert.strictEqual(JSON.stringify(diagnosticRoute.body).includes('private-main-key'), false);
  files.set('/etc/yt/schedule.json', JSON.stringify({ ...saved, scheduleSource: 'weekly' }));
  const weeklyCache = JSON.parse(files.get('/etc/yt/youtube-schedule.json'));
  weeklyCache.fingerprint = youtubeFingerprint({ ...saved, scheduleSource: 'weekly' });
  files.set('/etc/yt/youtube-schedule.json', JSON.stringify(weeklyCache));
  const previewOnly = await invokeRoute(handler, 'GET', '/api/schedule/youtube');
  assert.strictEqual(previewOnly.body.fresh, true);
  assert.strictEqual(previewOnly.body.events[0].eligible, false, 'preview discovery must not enable automation');
  files.set('/etc/yt/schedule.json', JSON.stringify(saved));
  weeklyCache.fingerprint = youtubeFingerprint(saved);
  files.set('/etc/yt/youtube-schedule.json', JSON.stringify(weeklyCache));
  assert.strictEqual(JSON.stringify(preview.body).includes('private-fixture'), false);
  assert.strictEqual(JSON.stringify(preview.body).includes('private-main-key'), false);
  files.set('/etc/yt/secrets/youtube-stream-key', 'changed-key');
  assert.strictEqual((await invokeRoute(handler, 'GET', '/api/schedule/youtube')).body.fresh, false,
    'changing ingestion credentials must invalidate eligibility immediately');
  files.set('/etc/yt/secrets/youtube-stream-key', 'private-main-key');
  const old = JSON.parse(files.get('/etc/yt/youtube-schedule.json'));
  old.fetchedAt = now - 601;
  files.set('/etc/yt/youtube-schedule.json', JSON.stringify(old));
  const stale = await invokeRoute(handler, 'GET', '/api/schedule/youtube');
  assert.strictEqual(stale.body.fresh, false);
  assert.strictEqual(stale.body.events[0].eligible, false);
  files.set('/run/streamer-youtube-owner.json', JSON.stringify({
    owner: { events: [{ id: 'broadcast-one', end: now + 3600 }] }
  }));
  const owned = await invokeRoute(handler, 'GET', '/api/schedule');
  assert.strictEqual(owned.body.nextStop, new Date((now + 3600) * 1000).toISOString(),
    'an owned deadline must remain visible during discovery outages');
  files.set('/etc/yt/mode', 'azure');
  const unavailable = await invokeRoute(handler, 'PUT', '/api/schedule', { scheduleSource: 'youtube', youtube: settings });
  assert.strictEqual(unavailable.status, 400);
}

async function testManualYouTubeScheduleCheck() {
  const now = Math.floor(Date.now() / 1000);
  const schedule = { scheduleSource: 'youtube', youtube: { provider: 'yt-dlp', manualStudioChecks: true } };
  const fixture = ({ mode = 'local', source = 'youtube', state = 'inactive', retryAt, startFails = false } = {}) => {
    const files = new Map([
      ['/etc/yt/mode', mode],
      ['/etc/yt/schedule.json', JSON.stringify({ ...schedule, scheduleSource: source })],
      ['/etc/yt/youtube-sync-status.json', JSON.stringify({ ok: !retryAt, checkedAt: now - 60, retryAt })]
    ]);
    let finish;
    let starts = 0;
    const handler = loadBackend({
      fs: {
        readFileSync(file) {
          if (!files.has(file)) throw new Error('Missing fixture');
          return files.get(file);
        },
        existsSync: file => files.has(file)
      },
      child_process: {
        execFile(command, args, options, callback) {
          assert.strictEqual(command, 'systemctl');
          if (args[0] === 'show') {
            assert.strictEqual(args[1], 'streamer.service');
            callback(state === 'unknown' ? new Error('Unavailable') : null, `ActiveState=${state}\n`);
          } else {
            assert.deepStrictEqual(Array.from(args), ['start', 'youtube-sync.service']);
            starts++;
            finish = callback;
            if (startFails) callback(new Error('Failed to run service'));
          }
        }
      }
    });
    const check = () => invokeRoute(handler, 'POST', '/api/schedule/youtube/refresh');
    return { check, starts: () => starts, finish: () => finish(null), files };
  };
  for (const [options, expected, starts] of [
    [{ mode: 'azure' }, 409, 0],
    [{ source: 'weekly' }, 409, 0],
    [{ state: 'active' }, 409, 0],
    [{ state: 'unknown' }, 503, 0],
    [{ retryAt: now + 60 }, 429, 0],
    [{ startFails: true }, 503, 1]
  ]) {
    const test = fixture(options);
    assert.strictEqual((await test.check()).status, expected, JSON.stringify(options));
    assert.strictEqual(test.starts(), starts);
  }
  const test = fixture();
  const pending = test.check();
  assert.strictEqual((await test.check()).status, 409, 'two requests must not start two checks');
  assert.strictEqual(test.starts(), 1);
  test.files.set('/etc/yt/youtube-sync-status.json', JSON.stringify({ ok: true, checkedAt: now }));
  test.files.set('/etc/yt/youtube-schedule.json', JSON.stringify({
    fingerprint: youtubeFingerprint(schedule),
    keyFingerprint: require('crypto').createHash('sha256')
      .update(JSON.stringify({ landscape: null, portrait: null })).digest('hex'),
    fetchedAt: now,
    events: [{ id: 'new', title: 'New broadcast', profile: 'portrait',
      start: now + 3600, end: now + 7200, errors: [], status: 'ready' }]
  }));
  test.finish();
  const result = await pending;
  assert.strictEqual(result.status, 200);
  assert.strictEqual(result.body.sync.checkedAt, now);
  assert.strictEqual(result.body.events[0].title, 'New broadcast');
  assert.strictEqual(result.body.events[0].eligible, true);

  const skipped = test.check();
  await Promise.resolve();
  test.finish();
  assert.strictEqual((await skipped).status, 503, 'systemd no-op is not a successful fresh check');

  const failed = test.check();
  await Promise.resolve();
  test.files.set('/etc/yt/youtube-sync-status.json', JSON.stringify({
    ok: false, checkedAt: now + 1, retryAt: now + 60, error: 'YouTube discovery failed'
  }));
  test.finish();
  assert.strictEqual((await failed).body.error, 'YouTube discovery failed');
  assert.strictEqual((await test.check()).status, 429);
}

async function testManualYouTubeScheduleButton() {
  const source = require('fs').readFileSync(require.resolve('../web/frontend/app.js'), 'utf8');
  const fragment = source.slice(source.indexOf('function renderYouTubeScheduleCheck()'), source.indexOf('function schedulePresentation('));
  const elements = new Map();
  const element = id => {
    if (!elements.has(id)) elements.set(id, { setAttribute(key, value) { this[key] = value; } });
    return elements.get(id);
  };
  let requests = 0;
  let resolve;
  const context = require('vm').createContext({
    scheduleTimes: { youtubeAvailable: true, scheduleSource: 'youtube' },
    lastStreamerSnapshot: { state: 'inactive' }, playbackUnavailable: false,
    currentDiagnostics: { next_action: { action: 'scheduled_start' } },
    youtubeScheduleCheckPending: false, youtubeSchedulePreview: null,
    document: { getElementById: element }, fmtDate: String,
    showStatus(node, text) { node.textContent = text; },
    renderYouTubePreview(data) { context.youtubeSchedulePreview = data; },
    async loadDiagnostics() {},
    api(route, opts) {
      assert.strictEqual(route, '/api/schedule/youtube/refresh');
      assert.strictEqual(opts.method, 'POST');
      requests++;
      return new Promise(done => { resolve = done; });
    }
  });
  require('vm').runInContext(fragment, context);
  const button = element('check-youtube-schedule');
  context.renderYouTubeScheduleCheck();
  assert.strictEqual(button.hidden, false);
  const pending = context.checkYouTubeSchedule();
  await context.checkYouTubeSchedule();
  assert.strictEqual(requests, 1);
  assert.strictEqual(button['aria-disabled'], 'true');
  resolve({ sync: { checkedAt: 123, ok: true }, events: [] });
  await pending;
  assert.strictEqual(button['aria-disabled'], 'false');
  assert.match(element('youtube-last-checked').textContent, /Last YouTube check: 123000/);
  assert.match(element('youtube-schedule-check-status').textContent, /No eligible broadcasts/);
  for (const [player, times, unavailable] of [
    [{ state: 'active' }, context.scheduleTimes, false],
    [{ state: 'inactive', queueHold: true }, context.scheduleTimes, false],
    [{ state: 'inactive' }, { youtubeAvailable: true, scheduleSource: 'weekly' }, false],
    [{ state: 'inactive' }, { youtubeAvailable: false, scheduleSource: 'youtube' }, false],
    [{ state: 'inactive' }, context.scheduleTimes, true]
  ]) {
    Object.assign(context, { lastStreamerSnapshot: player, scheduleTimes: times, playbackUnavailable: unavailable });
    context.renderYouTubeScheduleCheck();
    assert.strictEqual(button.hidden, true);
  }
}

function testProgressiveQueueDisplay() {
  const vm = require('vm');
  const source = require('fs').readFileSync(require.resolve('../web/frontend/app.js'), 'utf8');
  const start = source.indexOf('function renderLiveQueue(');
  const end = source.indexOf('async function submitQueueAction(', start);
  const node = () => ({
    children: [], dataset: {}, listeners: {},
    set innerHTML(value) { this.children = []; },
    append(...children) { this.children.push(...children); },
    appendChild(child) { this.children.push(child); },
    setAttribute() {},
    addEventListener(event, callback) { this.listeners[event] = callback; }
  });
  const elements = new Map();
  const element = id => {
    if (!elements.has(id)) elements.set(id, node());
    return elements.get(id);
  };
  const sortables = [];
  const actions = [];
  const context = {
    liveQueue: null, liveCurrentFile: null, liveQueueHold: false,
    pendingQueueAction: null, queueView: 'collapsed', queueDragging: false,
    renderedQueue: '', queueSortable: null,
    document: { getElementById: element, createElement: node, querySelectorAll: () => [] },
    Sortable: class {
      constructor(list, options) { sortables.push(options); }
      destroy() {}
    },
    showStatus() {},
    submitQueueAction(operation, values) { actions.push({ operation, files: Array.from(values.files) }); }
  };
  vm.createContext(context);
  vm.runInContext(source.slice(start, end), context);
  const queue = {
    session: 'queue-display', revision: 1, ready: true,
    items: Array.from({ length: 12 }, (_, i) => ({ file: `sermon-${i}.mp4` }))
  };
  context.renderLiveQueue(queue);
  const list = element('live-queue-list');
  assert.strictEqual(list.hidden, true);
  assert.strictEqual(list.children.length, 0);
  element('queue-expand').listeners.click();
  assert.strictEqual(list.hidden, false);
  assert.strictEqual(list.children.length, 5);
  assert.strictEqual(element('queue-expand').textContent, 'Show all (12)');
  list.children[0].children[2].children[1].listeners.click();
  assert.deepStrictEqual(actions.at(-1).files, [
    queue.items[1].file, queue.items[0].file, ...queue.items.slice(2).map(item => item.file)
  ], 'non-drag reorder must preserve the undisplayed queue');
  const sorting = sortables.at(-1);
  sorting.onStart();
  list.children.push(list.children.shift());
  sorting.onEnd();
  assert.deepStrictEqual(actions.at(-1).files, [
    ...queue.items.slice(1, 5).map(item => item.file), queue.items[0].file,
    ...queue.items.slice(5).map(item => item.file)
  ], 'reordering the first five must preserve the entire hidden queue');
  element('queue-expand').listeners.click();
  assert.strictEqual(list.children.length, 12);
  assert.strictEqual(element('queue-expand').hidden, true);
  element('queue-collapse').listeners.click();
  assert.strictEqual(list.hidden, true);
  assert.strictEqual(list.children.length, 0);
  context.renderLiveQueue({ ...queue, revision: 2, items: queue.items.slice(0, 3) });
  element('queue-expand').listeners.click();
  assert.strictEqual(list.children.length, 3);
  assert.strictEqual(element('queue-expand').hidden, true);
  context.renderLiveQueue({ ...queue, revision: 3, items: [] });
  assert.strictEqual(element('queue-expand').disabled, true);
}

async function testUnconfirmedUpdate(fetch) {
  const fs = require('fs');
  const vm = require('vm');
  const source = fs.readFileSync(require.resolve('../web/frontend/app.js'), 'utf8');
  const start = source.indexOf("  applyBtn.addEventListener('click',");
  const end = source.indexOf('  // Step 2b: Cancel', start);
  assert(start >= 0 && end > start);
  let handler;
  let message;
  let successful;
  vm.runInNewContext(source.slice(start, end), {
    applyBtn: { addEventListener(event, callback) { handler = callback; } },
    cancelBtn: {},
    actions: { style: {} },
    status: {},
    output: {},
    getBranch() { return 'main'; },
    fetch,
    showStatus(element, text, ok) { message = text; successful = ok; },
    resetUI() {}
  });
  await handler();
  assert.strictEqual(successful, false);
  assert.strictEqual(message, 'Update result could not be confirmed.');
}

function liveBackend(options = {}) {
  const state = {
    version: 1, session: 'session-one', revision: 3, ownerPid: 4242, ownerStart: '777',
    current: {
      file: '/mnt/blobfuse2/alpha.mp4', generation: 'generation-one', startedAt: 1, onAir: true,
      encoderPid: 4243, encoderStart: '888', telemetryPid: 4244, telemetryStart: '999'
    },
    upcoming: [{ file: '/mnt/blobfuse2/beta.mp4', ordinary: true }],
    explicitEmpty: false, actions: [], ...options.state
  };
  const stat = Array(20).fill('0');
  stat[0] = 'S';
  stat[19] = '777';
  const files = new Map([
    ['/run/streamer-control-state.json', JSON.stringify(state)],
    ['/proc/4242/stat', `4242 (bash) ${stat.join(' ')}`],
    ['/proc/4243/stat', `4243 (ffmpeg) ${stat.map((value, index) => index === 19 ? '888' : value).join(' ')}`],
    ['/proc/4244/stat', `4244 (python) ${stat.map((value, index) => index === 19 ? '999' : value).join(' ')}`],
    ['/etc/yt/playlist.txt', "file '/mnt/blobfuse2/alpha.mp4'\nfile '/mnt/blobfuse2/beta.mp4'\n"],
    ['/run/streamer-now.json', JSON.stringify({ file: state.current.file, startedAt: 1, duration: 100 })]
  ]);
  const calls = [];
  const handler = loadBackend({
    fs: {
      readFileSync(filename) {
        if (!files.has(filename)) throw new Error('Missing file');
        return files.get(filename);
      },
      existsSync(filename) { return files.has(filename); },
      readdirSync() { return ['alpha.mp4', 'beta.mp4', 'gamma.mp4']; },
      writeFileSync(filename, text) { files.set(filename, text); },
      renameSync(from, to) { files.set(to, files.get(from)); files.delete(from); },
      unlinkSync(filename) { files.delete(filename); }
    },
    child_process: {
      execFileSync(command, args) {
        calls.push(command);
        if (command === 'systemctl' && args[0] === 'show') {
          if (options.serviceError) throw new Error('systemctl unavailable');
          return options.active === false ? 'inactive\n' : 'active\n';
        }
        if (command === 'systemctl' && options.active === false) throw new Error('Stopped');
        return '10';
      },
      execFile(command, args, opts, callback) {
        calls.push(command);
        if (options.onExecFile) options.onExecFile(command, args);
        callback(options.serviceError ? new Error('systemctl unavailable') : null,
          `ActiveState=${options.active === false ? 'inactive' : 'active'}\n`);
      }
    },
    setInterval: options.setInterval,
    clearInterval: options.clearInterval
  });
  const command = { id: 'edit-one', operation: 'replace', files: ['beta.mp4'], session: state.session, revision: state.revision };
  return { state, files, calls, handler, command };
}

async function testManualOutputControls() {
  for (const invalid of [null, [], 1, {}, { streams: [] }, { streams: ['portrait', 'portrait'] },
    { streams: ['invalid'] }, { streams: 'portrait' }]) {
    assert.throws(() => validateOutputSelection(invalid));
  }
  assert.deepStrictEqual(validateOutputSelection({}, ['landscape', 'portrait']), ['landscape', 'portrait']);
  const serviceCalls = [];
  const fixture = liveBackend({ onExecFile(command, args) { serviceCalls.push([command, Array.from(args)]); } });
  fixture.files.set('/etc/yt/mode', 'local');
  fixture.files.set('/etc/yt/secrets/youtube-stream-key', 'fixture-landscape');
  fixture.files.set('/etc/yt/secrets/youtube-stream-key-portrait', 'fixture-portrait');
  fixture.files.set('/run/streamer-active-landscape', '');
  const change = await invokeRoute(fixture.handler, 'POST', '/api/streamer/outputs', { streams: ['portrait'] });
  assert.strictEqual(change.status, 200);
  assert(fixture.files.has('/run/streamer-active-portrait'));
  assert(!fixture.files.has('/run/streamer-active-landscape'));
  assert(fixture.files.has('/run/streamer-manual-override'));
  assert.deepStrictEqual(serviceCalls.at(-1), ['systemctl', ['restart', 'streamer.service']]);
  const before = JSON.stringify([...fixture.files]);
  const empty = await invokeRoute(fixture.handler, 'POST', '/api/streamer/outputs', { streams: [] });
  assert.strictEqual(empty.status, 400);
  assert.strictEqual(JSON.stringify([...fixture.files]), before, 'empty selection must not trigger fallback output');
  fixture.files.delete('/etc/yt/secrets/youtube-stream-key');
  const missing = await invokeRoute(fixture.handler, 'POST', '/api/streamer/outputs', { streams: ['landscape'] });
  assert.strictEqual(missing.status, 409);
  assert(fixture.files.has('/run/streamer-active-portrait'));
  fixture.files.set('/run/streamer-stop-after-current', '');
  const pending = await invokeRoute(fixture.handler, 'POST', '/api/streamer/outputs', { streams: ['portrait'] });
  assert.strictEqual(pending.status, 409);
  const stopped = liveBackend({ active: false });
  assert.strictEqual((await invokeRoute(stopped.handler, 'POST', '/api/streamer/outputs', { streams: ['portrait'] })).status, 409);
  fixture.files.delete('/run/streamer-stop-after-current');
  const start = await invokeRoute(fixture.handler, 'POST', '/api/streamer/start', { streams: ['portrait'] });
  assert.strictEqual(start.status, 200);
  assert.deepStrictEqual(serviceCalls.at(-1), ['systemctl', ['start', 'streamer.service']]);
  assert(!fixture.files.has('/run/streamer-active-landscape'));
}

async function testCancelChurchResume() {
  const fixture = liveBackend({ active: false });
  const ownerFile = '/run/streamer-youtube-owner.json';
  const cancelFile = '/run/streamer-youtube-cancel-resume.json';
  const now = Date.now() / 1000;
  const state = { decision: { command: 'HOLD', observedAt: now - 1 },
    owner: { events: [{ id: 'broadcast' }] },
    handoff: { reason: 'church', disconnectedAt: now - 35, ids: ['broadcast'], completed: [] } };
  fixture.files.set('/etc/yt/mode', 'local');
  fixture.files.set('/etc/yt/schedule.json', JSON.stringify({ scheduleSource: 'youtube', youtube: { provider: 'yt-dlp' } }));
  fixture.files.set('/etc/yt/youtube-local.json', JSON.stringify({ rolloverEnabled: true, resumeChurchLive: true }));
  fixture.files.set(ownerFile, JSON.stringify(state));
  const scope = [state.handoff.disconnectedAt, ['broadcast']];
  const cancelResume = handler => invokeRoute(handler, 'POST', '/api/streamer/cancel-resume', { scope });
  const running = liveBackend();
  for (const file of ['/etc/yt/mode', '/etc/yt/schedule.json', '/etc/yt/youtube-local.json', ownerFile]) {
    running.files.set(file, fixture.files.get(file));
  }
  assert.strictEqual((await cancelResume(running.handler)).status, 409, 'already resumed playback requires Stop now');
  assert(!running.files.has(cancelFile));
  const snapshot = async () => (await invokeRoute(fixture.handler, 'GET', '/api/streamer')).body;
  assert.deepStrictEqual((await snapshot()).churchPauseScope, scope);
  const cancel = request => invokeRoute(fixture.handler, 'POST', '/api/streamer/cancel-resume', { scope: request });
  assert.strictEqual((await cancel([now - 60, ['broadcast']])).status, 409, 'stale scope must not cancel a different pause');
  assert(!fixture.files.has(cancelFile));
  assert.strictEqual((await cancel(scope)).status, 202);
  assert.deepStrictEqual(JSON.parse(fixture.files.get(cancelFile)), scope);
  assert.strictEqual((await snapshot()).churchPauseScope, null, 'hide the action while cancellation is pending');
  assert.deepStrictEqual(JSON.parse(fixture.files.get(ownerFile)), state, 'only the scheduler may change ownership');
  assert(!fixture.files.has('/run/streamer-manual-stop'), 'future scheduled broadcasts must not be suppressed');
  fixture.files.delete(cancelFile);
  state.handoff.completed = ['broadcast'];
  fixture.files.set(ownerFile, JSON.stringify(state));
  assert.strictEqual((await snapshot()).churchPauseScope, null);
  assert.strictEqual((await cancel(scope)).status, 409, 'an ended broadcast has no resume to cancel');
}

async function testPausedPlaybackControls() {
  const source = require('fs').readFileSync(require.resolve('../web/frontend/app.js'), 'utf8');
  const controls = source.slice(source.indexOf('function renderPlaybackControls('), source.indexOf('\nfunction renderOutputControls('));
  const handlerStart = source.indexOf("document.getElementById('streamer-stop').addEventListener");
  const handler = source.slice(handlerStart, source.indexOf("\ndocument.getElementById('streamer-skip')", handlerStart));
  const elements = new Map();
  const element = id => {
    if (!elements.has(id)) elements.set(id, { addEventListener(_, fn) { this.click = fn; } });
    return elements.get(id);
  };
  const calls = [];
  const inactive = { active: false, state: 'inactive' };
  const scope = [1, ['broadcast']];
  const context = require('vm').createContext({
    document: { getElementById: element }, manualActionPending: false, pendingQueueAction: null,
    outputSnapshot: inactive, confirmPlayback: async () => true,
    runPlaybackCommand: async request => request(),
    api: (url, options) => calls.push([url, options.body && JSON.parse(options.body)])
  });
  require('vm').runInContext(controls + handler, context);
  const stop = element('streamer-stop');
  context.renderPlaybackControls(inactive);
  assert.strictEqual(stop.hidden, true);
  context.outputSnapshot = { ...inactive, churchPauseScope: scope };
  context.renderPlaybackControls(context.outputSnapshot);
  assert.strictEqual(stop.textContent, 'Cancel resume');
  assert(!stop.hidden && !stop.disabled && element('streamer-skip').hidden && element('streamer-stop-after').hidden);
  await stop.click({ currentTarget: stop });
  assert.deepStrictEqual(calls, [['/api/streamer/cancel-resume', { scope }]]);
  context.confirmPlayback = async () => {
    context.outputSnapshot = { state: 'active', active: true };
    context.renderPlaybackControls(context.outputSnapshot);
    return true;
  };
  await stop.click({ currentTarget: stop });
  assert.strictEqual(calls.length, 1, 'a changed playback state cannot turn resume cancellation into Stop now');
}

async function testLiveCommands() {
  const fixture = liveBackend();
  const { handler, command, files } = fixture;
  const submit = changes => invokeRoute(handler, 'POST', '/api/streamer/queue', { ...command, ...changes });
  assert.strictEqual((await submit({ revision: 0 })).status, 409);
  assert.strictEqual((await submit({ files: ['beta.mp4', 'beta.mp4'] })).status, 400);
  assert.strictEqual((await submit({ files: ['../beta.mp4'] })).status, 400);
  assert.strictEqual((await submit({ files: ['alpha.mp4'] })).status, 409);
  assert.strictEqual((await invokeRoute(handler, 'POST', '/api/streamer/queue', null)).status, 400);
  const accepted = await submit({});
  assert.strictEqual(accepted.status, 202);
  assert.strictEqual(accepted.body.action.status, 'accepted');
  assert.strictEqual(JSON.parse(files.get('/run/streamer-control-request.json')).revision, 3);
  assert.strictEqual(files.has('/run/streamer-playlist.json'), false, 'backend must not write applied player state');
  assert.strictEqual(files.has('/etc/yt/playlist-config.json'), false, 'live edits must not persist');
  assert.strictEqual((await submit({ id: 'other-client' })).status, 409);
  assert.strictEqual((await submit({})).status, 202, 'retrying the same pending action is idempotent');
  const lookup = await invokeRoute(handler, 'GET', '/api/streamer/actions/edit-one');
  assert.strictEqual(lookup.body.action.status, 'accepted');
  files.delete('/run/streamer-control-request.json');
  fixture.state.actions = [{ id: command.id, status: 'applied', operation: 'now' }];
  files.set('/run/streamer-control-state.json', JSON.stringify(fixture.state));
  assert.strictEqual((await submit({ operation: 'now', file: 'alpha.mp4' })).status, 200,
    'an already-applied action must not interrupt twice');
  fixture.state.nextLocked = true;
  files.set('/run/streamer-control-state.json', JSON.stringify(fixture.state));
  const locked = await submit({ id: 'late-change' });
  assert.strictEqual(locked.status, 409);
  assert.match(locked.body.error, /locked until the transition/);
  assert(!files.has('/run/streamer-control-request.json'));
  files.set('/proc/4242/stat', 'different process');
  assert.strictEqual((await submit({ id: 'new-command' })).status, 503);
  const stopped = liveBackend({ active: false });
  assert.strictEqual((await invokeRoute(stopped.handler, 'POST', '/api/streamer/queue', stopped.command)).status, 409);
}

async function testLiveSnapshotAndSavedOnly() {
  const fixture = liveBackend({ state: { upcoming: [], explicitEmpty: true } });
  const response = await invokeRoute(fixture.handler, 'GET', '/api/streamer');
  assert.deepStrictEqual(response.body.upNext, [], 'an intentional empty queue must not fall back to saved rotation');
  assert.strictEqual(response.body.queue.explicitEmpty, true);
  const saved = await invokeRoute(fixture.handler, 'PUT', '/api/videos', {
    videos: [{ file: 'beta.mp4', enabled: true }], applyToLive: false
  });
  assert.strictEqual(saved.status, 200);
  assert.strictEqual(fixture.files.has('/run/streamer-control-request.json'), false);
  const applied = await invokeRoute(fixture.handler, 'PUT', '/api/videos', {
    videos: [{ file: 'beta.mp4', enabled: true }]
  });
  assert.strictEqual(applied.status, 200);
  assert.strictEqual(applied.body.runtimeUpdated, false);
  assert.strictEqual(applied.body.runtimePending, true);
  assert.strictEqual(JSON.parse(fixture.files.get('/run/streamer-control-request.json')).operation, 'reset');
  const unavailable = liveBackend({ serviceError: true });
  const unknown = await invokeRoute(unavailable.handler, 'GET', '/api/streamer');
  assert.strictEqual(unknown.body.state, 'unknown');
  assert.strictEqual(unknown.body.playbackHealth.status, 'unknown',
    'failed operational sampling must not claim playback is stopped or healthy');
  const resumed = liveBackend();
  resumed.files.set('/run/streamer-now.json', JSON.stringify({
    file: resumed.state.current.file, startedAt: 1, duration: 100, offsetSeconds: 30
  }));
  resumed.files.set('/run/streamer-progress.json', JSON.stringify({
    generation: resumed.state.current.generation, elapsed: 15, at: Date.now() / 1000, speed: 1
  }));
  const progress = (await invokeRoute(resumed.handler, 'GET', '/api/streamer')).body.progress;
  assert.strictEqual(progress.elapsed, 45, 'measured time must include the resumed input position');
  assert.strictEqual(progress.duration, 100, 'duration stays relative to the complete source');
}

function testMeasuredHealth() {
  const current = { generation: 'new', startedAt: 100 };
  const history = {};
  const sample = (at, elapsed, speed = 1) => ({ generation: 'new', at, elapsed, speed });
  assert.strictEqual(playbackHealth(current, sample(105, 5), 105, history).status, 'starting');
  assert.strictEqual(playbackHealth(current, sample(121, 21), 121, history).status, 'healthy');
  assert.strictEqual(playbackHealth(current, sample(130, 21), 130, history).status, 'healthy');
  assert.strictEqual(playbackHealth(current, sample(137, 21), 137, history).status, 'stalled');
  assert.strictEqual(playbackHealth(current, sample(150, 40, 0.7), 150, history).status, 'healthy');
  assert.strictEqual(playbackHealth(current, sample(171, 51, 0.7), 171, history).status, 'slow');
  assert.strictEqual(playbackHealth(current, sample(172, 52), 172, history).status, 'healthy');
  assert.strictEqual(playbackHealth(current, sample(172, 52), 180, history).status, 'unknown');
  assert.strictEqual(playbackHealth(current, { ...sample(180, 1), generation: 'previous' }, 180, history).status, 'unknown');
  assert.strictEqual(playbackHealth({ generation: 'restarted', startedAt: 180 }, null, 181, history).status, 'starting');
  assert.deepStrictEqual(playbackHealth({ generation: 'retry', startedAt: 180, encoderExitStatus: 234 },
    null, 181, history), { status: 'stalled', reason: 'Encoder exited (234); retrying this video' });
}

function testStaleProgressAndCollectorFailure() {
  const current = { generation: 'new', startedAt: 100, onAir: true };
  const sample = { generation: 'new', at: 121, elapsed: 21, speed: 1 };
  const alive = { encoderAlive: true, telemetryAlive: true };
  assert.strictEqual(playbackHealth(current, sample, 122, {}, alive).status, 'healthy');
  assert.strictEqual(playbackHealth(current, sample, 129, {}, alive).status, 'unknown',
    'briefly stale progress must not immediately claim a stall');
  assert.strictEqual(playbackHealth(current, sample, 140, {}, alive).status, 'stalled',
    'a running encoder with a live collector and no fresh progress must report a stall');
  assert.strictEqual(playbackHealth(current, sample, 140, {}, { ...alive, telemetryAlive: false }).status, 'unknown');
  assert.strictEqual(playbackHealth(current, { ...sample, at: 140 }, 140, {},
    { ...alive, encoderAlive: false }).status, 'unknown', 'a dead encoder must not look healthy from its final sample');
  assert.notStrictEqual(playbackHealth(current, { ...sample, end: true }, 140, {}, alive).status, 'stalled',
    'finite completion is not a stall');
  assert.strictEqual(playbackHealth({ ...current, generation: 'next' }, sample, 140, {}, alive).status, 'unknown');
}

async function testProcessIdentityHealth() {
  const fixture = liveBackend();
  const progress = { generation: 'generation-one', at: Date.now() / 1000 - 25, elapsed: 21, speed: 1 };
  fixture.files.set('/run/streamer-progress.json', JSON.stringify(progress));
  const snapshot = () => invokeRoute(fixture.handler, 'GET', '/api/streamer');
  const stalled = await snapshot();
  assert.strictEqual(stalled.body.playbackHealth.status, 'stalled');
  assert(stalled.body.playbackHealth.age >= 25);
  const reader = fixture.files.get('/proc/4244/stat');
  fixture.files.set('/proc/4244/stat', reader.replace('(python) S', '(python) Z'));
  assert.strictEqual((await snapshot()).body.playbackHealth.status, 'unknown', 'zombie collectors are not live');
  fixture.files.set('/proc/4244/stat', reader.replace(/999$/, '1000'));
  assert.strictEqual((await snapshot()).body.playbackHealth.status, 'unknown', 'reused PIDs must not imply a live collector');
  fixture.files.set('/proc/4244/stat', reader);
  fixture.files.delete('/proc/4243/stat');
  fixture.files.set('/run/streamer-progress.json', JSON.stringify({ ...progress, at: Date.now() / 1000 }));
  assert.strictEqual((await snapshot()).body.playbackHealth.status, 'unknown', 'old samples cannot mask an exited encoder');
}

function testPlaybackHealthFeedback() {
  const source = require('fs').readFileSync(require.resolve('../web/frontend/app.js'), 'utf8');
  const start = source.indexOf('function diagnosticValue(');
  const end = source.indexOf('\nasync function loadDiagnostics(', start);
  assert(start >= 0 && end > start);
  for (const health of [
    { status: 'stalled', speed: 1, age: 25.9, reason: 'no new encoder progress' },
    { status: 'unknown', reason: 'telemetry reader unavailable' }
  ]) {
    const elements = new Map();
    const component = { severity: 'ok', reason: 'Fixture healthy', stale: false };
    require('vm').runInNewContext(source.slice(start, end) + '\nrenderDiagnostics(data);', {
      data: { schema_version: 1, severity: health.status === 'stalled' ? 'error' : 'unknown',
        summary: health.reason, next_action: { action: 'continue_weekly_schedule', at: null },
        components: { playback: { ...component, actual: 'active' },
          encoder: { ...component, severity: health.status === 'stalled' ? 'error' : 'unknown',
            reason: health.reason, status: health.status, speed: health.speed, sample_age_seconds: health.age },
          services: { ...component, units: {} }, scheduling: { ...component, source: 'weekly' },
          resources: component, storage: component, auth: { ...component, mode: 'not_applicable' } } },
      document: {
        getElementById(id) {
          if (!elements.has(id)) elements.set(id, { querySelectorAll() { return []; } });
          return elements.get(id);
        }
      },
      esc: value => String(value), fmtDate() { return ''; }, fmtDuration() { return ''; }
    });
    const text = elements.get('health-grid').innerHTML;
    assert(text.includes(health.status) && text.includes(health.reason));
    if (health.age !== undefined) assert(text.includes('sample age seconds') && text.includes('25.90'));
    assert(!text.includes('NaN') && !text.includes('undefined'));
  }
}

async function testSharedEvents() {
  let tick;
  let intervalCount = 0;
  let cleared = 0;
  const fixture = liveBackend({
    setInterval(callback) { tick = callback; intervalCount++; return 1; },
    clearInterval() { cleared++; }
  });
  const connect = async () => {
    const req = new (require('events').EventEmitter)();
    Object.assign(req, { method: 'GET', url: '/api/streamer/events' });
    const writes = [];
    const res = {
      writableLength: 0, writeHead(status) { assert.strictEqual(status, 200); },
      flushHeaders() {}, write(text) { writes.push(text); return true; }, destroy() {}
    };
    await fixture.handler(req, res);
    return { req, writes };
  };
  const first = await connect();
  const second = await connect();
  tick();
  tick();
  assert.strictEqual(intervalCount, 1, 'multiple clients must share one observer');
  assert.strictEqual(fixture.calls.filter(command => command === 'systemctl').length, 1);
  assert.strictEqual(fixture.calls.includes('ffprobe'), false, 'events must not invoke ffprobe');
  assert(first.writes.some(text => text.startsWith('event: snapshot')));
  assert(second.writes.some(text => text.startsWith('event: snapshot')));
  first.req.emit('close');
  second.req.emit('close');
  assert.strictEqual(cleared, 1);
  let destroyed = false;
  writeEvent({ writableLength: 0, write() { return false; }, destroy() { destroyed = true; } }, 'event');
  assert.strictEqual(destroyed, true, 'slow clients must be disconnected rather than queued indefinitely');
}

(async () => {
  await testLiveStopTimeRoute();
  await testInterstitialSettings();
  await testDeploymentVersion();
  await testSkipRoute(true, false);
  await testSkipRoute(false, false);
  await testSkipRoute(true, true);
  await testUpdateResult(new Error('Updater exited 1'), 'Starting update...\n');
  await testUpdateResult(new Error('Updater exited 1'), '');
  await testUpdateResult(null, 'Update complete\n');
  await testLocalPlaylistSave();
  await testStorageRoutesScopePlaylistToSelectedLibrary();
  await testStorageBackupFormKeepsOrderAndRequiresAnExplicitSave();
  await testYouTubeScheduleRoutes();
  await testManualYouTubeScheduleCheck();
  await testManualYouTubeScheduleButton();
  testProgressiveQueueDisplay();
  await testLiveCommands();
  await testManualOutputControls();
  await testCancelChurchResume();
  await testPausedPlaybackControls();
  await testLiveSnapshotAndSavedOnly();
  testMeasuredHealth();
  testStaleProgressAndCollectorFailure();
  await testProcessIdentityHealth();
  testPlaybackHealthFeedback();
  await testSharedEvents();
  await testUnconfirmedUpdate(async () => { throw new Error('Network unavailable'); });
  await testUnconfirmedUpdate(async () => ({
    async json() { throw new Error('Unreadable response'); }
  }));
  console.log('Streamer state tests passed.');
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});