/* Publish the DDMP management build to its dedicated test bucket. */
const crypto = require('crypto')
const fs = require('fs')
const path = require('path')

const [action, dependencies, dist, backup] = process.argv.slice(2)
const OSS = require(path.join(dependencies, 'ali-oss'))
const bucket = 'digital-defocusing-myopia-prevention-test'
const client = new OSS({
  bucket,
  region: 'oss-cn-beijing',
  secure: true,
  timeout: 15000,
  accessKeyId: process.env.DDMP_OSS_ACCESS_KEY_ID,
  accessKeySecret: process.env.DDMP_OSS_ACCESS_KEY_SECRET,
})
const contentTypes = {
  '.html': 'text/html; charset=utf-8', '.js': 'application/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8', '.json': 'application/json; charset=utf-8',
  '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.gif': 'image/gif',
  '.ico': 'image/x-icon', '.svg': 'image/svg+xml',
  '.woff': 'font/woff', '.woff2': 'font/woff2', '.ttf': 'font/ttf', '.pdf': 'application/pdf',
}
const index = 'index.html'
const hash = (buffer, algorithm) => crypto.createHash(algorithm).update(buffer).digest('hex')
const manifest = backup && path.join(backup, 'changes.jsonl')

function listFiles(directory, prefix = '') {
  return fs.readdirSync(directory, { withFileTypes: true }).flatMap(entry => {
    const key = prefix + entry.name
    if (entry.isDirectory()) return listFiles(path.join(directory, entry.name), key + '/')
    if (!entry.isFile()) throw new Error('InvalidStaticFile')
    return [key]
  })
}

async function head(key) {
  try {
    return (await client.head(key)).res.headers
  } catch (error) {
    if (error.status === 404 && error.code === 'NoSuchKey') return null
    throw error
  }
}

function etag(head) {
  return head && head.etag.replace(/"/g, '').toLowerCase()
}

async function publish() {
  const files = listFiles(dist).sort()
  if (!files.includes(index)) throw new Error('MissingIndex')
  for (const key of files.filter(key => key !== index).concat(index)) {
    const content = fs.readFileSync(path.join(dist, key))
    const expected = hash(content, 'md5')
    const previous = await head(key)
    const headers = {
      'Content-Type': contentTypes[path.extname(key).toLowerCase()] || 'application/octet-stream',
      'Cache-Control': /\.[a-f0-9]{8,}\./i.test(key) ? 'public, max-age=31536000, immutable' : 'no-cache',
    }
    if (etag(previous) === expected &&
        previous['content-type'] === headers['Content-Type'] &&
        previous['cache-control'] === headers['Cache-Control']) continue
    const record = { key, previous: etag(previous), expected, headers: {} }
    if (previous) {
      const result = await client.get(key)
      if (hash(result.content, 'md5') !== record.previous) throw new Error('ConcurrentObjectUpdate')
      const original = path.join(backup, 'objects', key)
      fs.mkdirSync(path.dirname(original), { recursive: true })
      fs.writeFileSync(original, result.content)
      for (const header of ['content-type', 'cache-control', 'content-disposition', 'content-encoding']) {
        if (previous[header]) record.headers[header] = previous[header]
      }
    }
    fs.appendFileSync(manifest, JSON.stringify(record) + '\n')
    await client.put(key, content, { headers })
    if (etag(await head(key)) !== expected) throw new Error('ObjectVerificationFailed')
  }
  console.log('bucket=' + bucket + ' objects=' + files.length)
}

async function rollback() {
  if (!fs.existsSync(manifest)) return
  for (const line of fs.readFileSync(manifest, 'utf8').trim().split('\n')) {
    const record = JSON.parse(line)
    const actual = etag(await head(record.key))
    if (actual === record.previous && record.previous !== record.expected) continue
    if (actual !== record.expected) throw new Error('ConcurrentObjectUpdate')
    if (record.previous) {
      await client.put(record.key, path.join(backup, 'objects', record.key), { headers: record.headers })
    } else if (record.key === index) {
      await client.delete(record.key)
    }
  }
}

async function main() {
  if (action === 'publish') await publish()
  if (action === 'rollback') await rollback()
  if (action === 'status' || action === 'publish') {
    const response = await client.get(index)
    const digest = hash(response.content, 'sha256')
    if (dist && digest !== hash(fs.readFileSync(path.join(dist, index)), 'sha256')) {
      throw new Error('IndexVerificationFailed')
    }
    console.log('oss_index_sha256=' + digest)
  }
}

main().catch(error => {
  console.error('OSS ' + (error.status || '') + ' ' + (error.code || error.message))
  process.exitCode = 1
})
