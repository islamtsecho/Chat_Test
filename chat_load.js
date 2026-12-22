import ws from 'k6/ws';
import { check, sleep } from 'k6';
import { Trend, Counter } from 'k6/metrics';

const USERS = Number(__ENV.USERS || 100);
const HOST = __ENV.HOST || 'ws://127.0.0.1:8000';
const RAMP_SECONDS = Number(__ENV.RAMP || 55);
const CHAT_SECONDS = Number(__ENV.CHAT || 60);
const SEND_INTERVAL_MS = Number(__ENV.INTERVAL || 500);

const msgLatency = new Trend('msg_latency', true);
const msgSent = new Counter('msg_sent');
const msgEchoed = new Counter('msg_echoed');
const wsErrors = new Counter('ws_errors');

export const options = {
  scenarios: {
    chat: {
      executor: 'per-vu-iterations',
      vus: USERS,
      iterations: 1,
      maxDuration: '2m',
    },
  },
  thresholds: {
    msg_latency: ['p(95)<500'],
    ws_errors: ['count==0'],
    msg_echoed: ['count>0'],
  },
};

export default function () {
  sleep(Math.random() * RAMP_SECONDS);

  const username = `user${__VU}`;
  let closedByUs = false;

  const res = ws.connect(`${HOST}/ws/${username}`, {}, (socket) => {
    socket.on('open', () => {
      socket.setInterval(() => {
        socket.send(JSON.stringify({ text: String(Date.now()) }));
        msgSent.add(1);
      }, SEND_INTERVAL_MS);

      socket.setTimeout(() => {
        closedByUs = true;
        socket.close();
      }, CHAT_SECONDS * 1000);
    });

    socket.on('message', (data) => {
      const msg = JSON.parse(data);
      if (msg.type === 'message' && msg.username === username) {
        msgEchoed.add(1);
        msgLatency.add(Date.now() - Number(msg.text));
      }
    });

    socket.on('error', () => wsErrors.add(1));

    socket.on('close', () => {
      if (!closedByUs) wsErrors.add(1);
    });
  });

  check(res, { 'status is 101': (r) => r && r.status === 101 });
}
