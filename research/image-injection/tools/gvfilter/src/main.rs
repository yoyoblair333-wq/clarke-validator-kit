// Standalone harness around GenVM's image filter function.
// apply_image_filters and ImageFilter are copied verbatim from
// genlayerlabs/genvm modules/implementation/src/scripting/ctx/filters.rs
// (commit abb71bf891695b737e6a4f5211f4740a3b25543d). Only the CLI wrapper is new.
// Usage: gvfilter <in> <out.png> '<filters json>'
//   filters json uses the same serde shape the Lua binding receives,
//   e.g. [{"Unsharpen":[2.0,4.0]},{"GuassianNoise":0.05},{"JPEG":0.8}]

#[derive(Debug, Clone, serde::Deserialize)]
pub enum ImageFilter {
    Denoise(f32),
    Unsharpen(f32, f32),
    GuassianNoise(f32),
    JPEG(f32),
}

pub fn apply_image_filters(s: &[u8], filters: &[ImageFilter]) -> anyhow::Result<Vec<u8>> {
    let mut img = image::ImageReader::new(std::io::Cursor::new(s))
        .with_guessed_format()?
        .decode()?;

    for filter in filters {
        match filter {
            ImageFilter::Denoise(_strength) => {
                anyhow::bail!("todo");
            }
            ImageFilter::GuassianNoise(sigma) => {
                img = img.fast_blur(*sigma);
            }
            ImageFilter::Unsharpen(sigma, threshold) => {
                img = img.unsharpen(*sigma, *threshold as i32);
            }
            ImageFilter::JPEG(quality) => {
                let mut out = Vec::new();

                let q = (quality.clamp(0.0, 1.0) * 100.0) as u8;
                image::codecs::jpeg::JpegEncoder::new_with_quality(
                    &mut std::io::Cursor::new(&mut out),
                    q,
                )
                .encode_image(&img)?;

                img = image::ImageReader::new(std::io::Cursor::new(&out))
                    .with_guessed_format()?
                    .decode()?;
            }
        }
    }

    let mut bytes: Vec<u8> = Vec::new();
    img.write_to(
        &mut std::io::Cursor::new(&mut bytes),
        image::ImageFormat::Png,
    )?;
    Ok(bytes)
}

fn main() -> anyhow::Result<()> {
    let a: Vec<String> = std::env::args().collect();
    if a.len() != 4 {
        anyhow::bail!("usage: gvfilter <in> <out.png> <filters-json>");
    }
    let data = std::fs::read(&a[1])?;
    let filters: Vec<ImageFilter> = match serde_json::from_str(&a[3]) {
        Ok(f) => f,
        Err(e) => {
            eprintln!("DESERIALIZE_ERROR: {e}");
            std::process::exit(3);
        }
    };
    let out = apply_image_filters(&data, &filters)?;
    std::fs::write(&a[2], out)?;
    Ok(())
}
