// Stands in for the two OpenStreetMap services of docs/app/e4b-commute-helper.md: `node fake-map.mjs <port>`.
import { createServer } from 'node:http';

const place = (road, number, postcode, town, lat, state) => ({ lat, lon: '9.1', address: { road, house_number: number, postcode, town, 'ISO3166-2-lvl4': `DE-${state}` } });
const PLACES = {
  Beispielstraße: [place('Beispielstraße', '2', '12345', 'Musterstadt', '48.1', 'BW')],
  Beispielweg: [place('Beispielweg', '1', '12345', 'Musterstadt', '48.2', 'BY')],
  Doppelgasse: [place('Doppelgasse', '3', '11111', 'Nordheim', '48.3', 'BW'), place('Doppelgasse', '3', '22222', 'Südheim', '48.4', 'BW')],
};

createServer((request, response) => {
  const { pathname, searchParams } = new URL(request.url, 'http://localhost');
  const street = Object.keys(PLACES).find((name) => searchParams.get('q')?.startsWith(name));
  const body = pathname === '/route' ? { trip: { summary: { length: 12.96 } } } : pathname === '/search' ? (PLACES[street] ?? []) : {};
  response.writeHead(200, { 'Content-Type': 'application/json' }).end(JSON.stringify(body));
}).listen(Number(process.argv[2]), '127.0.0.1');
