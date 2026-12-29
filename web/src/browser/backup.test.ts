// @vitest-environment node
import { describe, expect, it } from 'vitest';
import { seal, unseal } from './backup';

const content = new Uint8Array([80, 75, 3, 4, 10, 10, 0, 255]);
const bytes = async (blob: Blob) => new Uint8Array(await blob.arrayBuffer());

describe('backup file', () => {
  it('gives the same content back without a password', async () => {
    expect(await unseal(await bytes(await seal(content, '')), null)).toEqual(content);
  });

  it('gives the same content back with the password and says when one is needed', async () => {
    const file = await bytes(await seal(content, 'Grüße 1'));
    await expect(unseal(file, null)).rejects.toMatchObject({ problem: 'password_needed' });
    await expect(unseal(file, 'Grüße 2')).rejects.toMatchObject({ problem: 'wrong_password' });
    // The same word with separate accents, as another keyboard may send it.
    expect(await unseal(file, 'Grüße 1'.normalize('NFD'))).toEqual(content);
    expect(new TextDecoder().decode(file)).not.toContain('PK\x03\x04');
  });

  it('refuses a changed file, with and without a password', async () => {
    for (const password of ['', 'geheim']) {
      const file = await bytes(await seal(content, password));
      const last = file.length - 1;
      file[last] = (file[last] as number) ^ 1;
      await expect(unseal(file, password)).rejects.toMatchObject({ problem: password ? 'wrong_password' : 'damaged' });
      const head = await bytes(await seal(content, password));
      // The date in the head belongs to what is authenticated.
      const at = new TextDecoder().decode(head).indexOf('"created":"2') + 11;
      head[at] = 51;
      if (password) await expect(unseal(head, password)).rejects.toMatchObject({ problem: 'wrong_password' });
    }
  });

  it('knows foreign files, newer ones and a weakened key', async () => {
    const text = (value: string) => new TextEncoder().encode(value);
    await expect(unseal(content, null)).rejects.toMatchObject({ problem: 'not_ours' });
    await expect(unseal(text('{"version":1}\n{}\n'), null)).rejects.toMatchObject({ problem: 'not_ours' });
    await expect(unseal(text('opensteuer-backup\n{"format":2}\nx'), null)).rejects.toMatchObject({ problem: 'newer' });
    await expect(unseal(text('opensteuer-backup\nkaputt\nx'), null)).rejects.toMatchObject({ problem: 'damaged' });
    const weak = '{"format":1,"key":{"kdf":"PBKDF2-SHA-256","iterations":1,"salt":"AAAA"},"cipher":{"name":"AES-256-GCM","iv":"AAAA"}}';
    await expect(unseal(text(`opensteuer-backup\n${weak}\nx`), 'x')).rejects.toMatchObject({ problem: 'damaged' });
  });
});
