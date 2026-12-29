/*
 * pad-bridge.js - RFC 6455 WebSocket bridge for pad-reader (Node v8.12.0 compatible)
 * OLED-safe: stops screensaver inhibition and self-exits when no client is connected.
 */
var http = require('http');
var crypto = require('crypto');
var fs = require('fs');
var spawn = require('child_process').spawn;
var exec = require('child_process').exec;
var execFile = require('child_process').execFile;
var path = require('path');

var PORT = 9933;
var PID_FILE = '/tmp/doom-pad-bridge.pid';
var DIR = __dirname;
var IDLE_EXIT_MS = 15000;

// Kill previous instance if running
try {
  if (fs.existsSync(PID_FILE)) {
    var oldPid = parseInt(fs.readFileSync(PID_FILE, 'utf8').trim(), 10);
    if (oldPid && oldPid !== process.pid) {
      try { process.kill(oldPid, 'SIGTERM'); } catch (e) {}
    }
  }
} catch (e) {}
try { fs.writeFileSync(PID_FILE, String(process.pid)); } catch (e) {}

var clients = [];
var lastPadState = '{"type":"disconnected"}';
var lastClientTime = Date.now();
var exiting = false;

var readerPath = path.join(DIR, 'pad-reader');
try { fs.chmodSync(readerPath, 0o755); } catch (e) {}
var reader = spawn(readerPath, [], { stdio: ['ignore', 'pipe', 'ignore'] });

function cleanupAndExit() {
  if (exiting) return;
  exiting = true;
  try { reader.kill('SIGTERM'); } catch (e) {}
  setTimeout(function() {
    try { reader.kill('SIGKILL'); } catch (e) {}
  }, 200);
  try { fs.unlinkSync(PID_FILE); } catch (e) {}
  try { server.close(); } catch (e) {}
  process.exit(0);
}

process.on('SIGTERM', cleanupAndExit);
process.on('SIGINT', cleanupAndExit);

function sendWsText(socket, text) {
  try {
    var buf = Buffer.from(text, 'utf8');
    var len = buf.length;
    var header;
    if (len < 126) {
      header = Buffer.alloc(2);
      header[0] = 0x81;
      header[1] = len;
    } else {
      header = Buffer.alloc(4);
      header[0] = 0x81;
      header[1] = 126;
      header.writeUInt16BE(len, 2);
    }
    socket.write(Buffer.concat([header, buf]));
  } catch (e) {}
}

function broadcast(text) {
  for (var i = clients.length - 1; i >= 0; i--) {
    var sock = clients[i];
    if (sock.destroyed) {
      clients.splice(i, 1);
    } else {
      sendWsText(sock, text);
    }
  }
}

var lineBuf = '';
reader.stdout.on('data', function(chunk) {
  lineBuf += chunk.toString('utf8');
  var lines = lineBuf.split('\n');
  lineBuf = lines.pop();
  for (var i = 0; i < lines.length; i++) {
    var line = lines[i].trim();
    if (!line) continue;
    if (line.indexOf('"connected"') !== -1 || line.indexOf('"disconnected"') !== -1) {
      lastPadState = line;
    }
    broadcast(line);
  }
});

var server = http.createServer(function(req, res) {
  res.writeHead(200, { 'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*' });
  res.end('{"ok":true}');
});

server.on('upgrade', function(req, socket) {
  var key = req.headers['sec-websocket-key'];
  if (!key) { socket.destroy(); return; }
  var accept = crypto.createHash('sha1').update(key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').digest('base64');
  socket.write(
    'HTTP/1.1 101 Switching Protocols\r\n' +
    'Upgrade: websocket\r\n' +
    'Connection: Upgrade\r\n' +
    'Sec-WebSocket-Accept: ' + accept + '\r\n\r\n'
  );

  clients.push(socket);
  lastClientTime = Date.now();
  sendWsText(socket, lastPadState);

  socket.on('data', function() {
    lastClientTime = Date.now();
  });

  socket.on('close', function() {
    var idx = clients.indexOf(socket);
    if (idx !== -1) clients.splice(idx, 1);
    if (clients.length === 0) lastClientTime = Date.now();
  });
  socket.on('error', function() {});
});

// OLED-safe: self-exit cleanly if no WebSocket client is connected for IDLE_EXIT_MS.
// Screensaver inhibition is handled by the web app itself via registerScreenSaverRequest
// (which webOS automatically revokes when the app closes).
setInterval(function() {
  for (var i = clients.length - 1; i >= 0; i--) {
    if (clients[i].destroyed) clients.splice(i, 1);
  }
  if (clients.length > 0) {
    lastClientTime = Date.now();
  } else if (Date.now() - lastClientTime > IDLE_EXIT_MS) {
    cleanupAndExit();
  }
}, 3000);

server.listen(PORT, '127.0.0.1');
