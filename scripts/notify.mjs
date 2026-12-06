// Manda el aviso del día a todos los móviles suscritos.
// Lo ejecuta GitHub Actions cada vez que cambia data.json.
import fs from 'node:fs';
import webpush from 'web-push';

const publicKey = fs.readFileSync('vapid-public.txt', 'utf8').trim();
const privateKey = process.env.VAPID_PRIVATE_KEY;
if (!privateKey) {
  console.log('Falta el secreto VAPID_PRIVATE_KEY: no se manda ningún aviso.');
  process.exit(0);
}
webpush.setVapidDetails('https://juliogm-svg.github.io/pruebas-trade/', publicKey, privateKey.trim());

const data = JSON.parse(fs.readFileSync('data.json', 'utf8'));
let subs = JSON.parse(fs.readFileSync('subscriptions.json', 'utf8'));
if (!Array.isArray(subs)) subs = [subs];
if (!subs.length) {
  console.log('Todavía no hay ningún móvil suscrito.');
  process.exit(0);
}

const ordenes = data.para_manana || [];
let body = data.aviso || '';
if (!body) {
  body = ordenes.length
    ? ordenes.map((o) => `${o.orden} ${o.accion}${o.importe ? ` (${o.importe} €)` : ''} · ${o.estilo}`).join('\n')
    : 'Nada que hacer mañana.';
}
const payload = JSON.stringify({
  title: ordenes.length ? `Para mañana: ${ordenes.length} orden${ordenes.length > 1 ? 'es' : ''}` : 'Mi bolsa de prueba',
  body,
  url: './'
});

let fallos = 0;
for (const s of subs) {
  try {
    await webpush.sendNotification(s, payload, {TTL: 60 * 60 * 18});
    console.log('Aviso enviado.');
  } catch (e) {
    fallos++;
    console.log('No se pudo enviar a una suscripción:', e.statusCode || '', e.body || e.message);
  }
}
if (fallos === subs.length) process.exit(1);
