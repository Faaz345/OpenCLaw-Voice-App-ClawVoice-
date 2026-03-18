const fs = require('fs')
const path = require('path')
const os = require('os')
const Jimp = require('jimp')
const pngToIco = require('png-to-ico')

async function ensureSquarePng(inputPath) {
  const tempSquarePng = path.join(os.tmpdir(), 'clawvoice-icon-square.png')
  const img = await Jimp.read(inputPath)
  const size = Math.min(img.bitmap.width, img.bitmap.height)
  const x = Math.floor((img.bitmap.width - size) / 2)
  const y = Math.floor((img.bitmap.height - size) / 2)
  img.crop(x, y, size, size)
  await img.writeAsync(tempSquarePng)
  return tempSquarePng
}

async function main() {
  const repoRoot = path.resolve(__dirname, '..', '..', '..')
  const assetsDir = path.join(repoRoot, 'assets')
  const srcPng = path.join(assetsDir, 'clawvoice.png')
  const outIco = path.join(assetsDir, 'clawvoice.ico')

  if (!fs.existsSync(srcPng)) {
    throw new Error(`Source PNG not found: ${srcPng}`)
  }

  const squarePng = await ensureSquarePng(srcPng)
  const ico = await pngToIco(squarePng)
  fs.writeFileSync(outIco, ico)
  fs.rmSync(squarePng, { force: true })
  console.log(`Generated icon: ${outIco}`)
}

main().catch((err) => {
  console.error(err)
  process.exit(1)
})
