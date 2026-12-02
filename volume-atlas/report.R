html_text <- function(value) {
  value <- gsub("&", "&amp;", value, fixed = TRUE)
  value <- gsub("<", "&lt;", value, fixed = TRUE)
  gsub(">", "&gt;", value, fixed = TRUE)
}

display_num <- function(x, digits = 2, unit = "") {
  ifelse(is.finite(x), paste0(formatC(x, digits = digits, format = "f"), unit), "&mdash;")
}

heat_table <- function(cells) {
  values <- cells$median_of_window_medians_pct
  cap <- max(c(0, values[is.finite(values)]))
  colors <- grDevices::colorRampPalette(c("#edf2ec", "#a1ceba", "#4c9f88", "#176251"))(101)
  rows <- vapply(6:1, function(tier) {
    cols <- vapply(c("low", "middle", "high"), function(band) {
      cell <- cells[cells$tier == tier & cells$volume_band == band, , drop = FALSE]
      v <- cell$median_of_window_medians_pct
      intensity <- if (is.finite(v) && cap > 0) v / cap else 0
      bg <- if (is.finite(v)) colors[1L + round(intensity * 100)] else "#f4f2eb"
      fg <- if (intensity >= .76) "white" else "#132f26"
      sprintf('<td style="background:%s;color:%s"><b>%s</b><small>%d/%d windows</small></td>',
              bg, fg, display_num(v, 2, "%"), cell$usable_windows, cell$total_windows)
    }, character(1))
    label <- c("Lowest", "", "", "", "", "Highest")[tier]
    paste0('<tr><th scope="row">T', tier, ' <small>', label, '</small></th>',
           paste(cols, collapse = ""), '</tr>')
  }, character(1))
  paste0('<table><thead><tr><th>Price tier</th><th scope="col">Low volume</th>',
         '<th scope="col">Middle volume</th><th scope="col">High volume</th></tr></thead><tbody>',
         paste(rows, collapse = "\n"), '</tbody></table>')
}

cor_chart <- function(windows) {
  r <- windows$cor_absolute
  n <- length(r)
  x <- if (n == 1L) 314 else seq(52, 576, length.out = n)
  y <- 85 - 58 * r
  valid <- which(is.finite(r))
  guides <- vapply(c(-1, 0, 1), function(v) {
    sprintf('<path d="M52 %d H576" stroke="#d1d9d2"/><text x="38" y="%d" text-anchor="end">%s</text>',
            85 - 58 * v, 89 - 58 * v, v)
  }, character(1))
  paths <- points <- ""
  if (length(valid)) {
    # A missing coefficient breaks the line.
    runs <- split(valid, cumsum(c(TRUE, diff(valid) > 1)))
    paths <- vapply(runs, function(group) {
      sprintf('<polyline points="%s" fill="none" stroke="#177660" stroke-width="3"/>',
              paste(sprintf("%.2f,%.2f", x[group], y[group]), collapse = " "))
    }, character(1))
    points <- sprintf('<circle cx="%.2f" cy="%.2f" r="3" fill="#165746"><title>%s: %.3f</title></circle>',
                      x[valid], y[valid], windows$end[valid], r[valid])
  }
  dates <- if (n == 1L) {
    sprintf('<text x="314" y="170" text-anchor="middle">%s</text>', windows$end[1])
  } else {
    sprintf('<text x="52" y="170">%s</text><text x="576" y="170" text-anchor="end">%s</text>',
            windows$end[1], tail(windows$end, 1))
  }
  paste(c('<svg viewBox="0 0 600 180" role="img" aria-label="Correlation by rolling window end date">',
          guides, paths, points, dates, '</svg>'), collapse = "\n")
}

write_report <- function(result, path, source, price_rows, window, step) {
  windows <- result$windows
  current <- windows[nrow(windows), ]
  valid <- which(is.finite(result$summary$median_of_window_medians_pct))
  peak <- if (length(valid)) {
    best <- result$summary[valid[which.max(result$summary$median_of_window_medians_pct[valid])], ]
    sprintf('The largest displayed median is <strong>%s</strong>, observed in T%d at %s volume.',
            display_num(best$median_of_window_medians_pct, 2, "%"), best$tier, best$volume_band)
  } else "No cell meets the three-observation minimum."
  css <- '
    :root{color-scheme:light;--ink:#142d25;--dim:#52695c;--rule:#c5cfc5}
    *{box-sizing:border-box}body{margin:0;background:#f7f7ef;color:var(--ink);font:16px/1.55 "Inter",Arial,sans-serif}
    main{max-width:1000px;padding:26px 5% 50px;margin:auto}header{display:flex;justify-content:space-between;
    gap:12px;align-items:baseline;border-bottom:3px solid var(--ink);padding-bottom:10px;font-weight:700}
    header span{font-weight:400;color:var(--dim);font-size:.85rem}h1,h2{font-family:"Spectral",Georgia,serif;
    font-weight:500;line-height:1.08}h1{font-size:clamp(2.4rem,7vw,4.8rem);letter-spacing:-.05em;margin:26px 0 12px}
    h2{font-size:clamp(1.65rem,4vw,2.35rem);letter-spacing:-.035em;margin:0 0 4px}p{margin:5px 0 14px}
    .subtitle{font-size:1.1rem;max-width:66ch}.meta,.metrics{display:flex;gap:2em;flex-wrap:wrap;font-variant-numeric:tabular-nums}
    .metrics{border-block:1px solid var(--rule);padding:12px 0;margin:20px 0 28px}.metrics b{display:block;font-size:1.5rem}
    small,.note,.meta,.metrics span{color:var(--dim);font-size:.84rem}.panel{background:#fffefa;border:1px solid var(--rule);
    padding:clamp(12px,3vw,25px);margin:0 0 20px}.scroller{overflow-x:auto}table{border-spacing:4px;width:100%;font-variant-numeric:tabular-nums}
    th,td{padding:7px;text-align:center}thead th{font-size:.83rem}tbody th{text-align:left;white-space:nowrap}
    td small{display:block;color:inherit;font-size:.72rem}svg{width:100%;height:auto;max-height:250px}
    svg text{font:13px Arial,sans-serif;fill:#455d50}footer{border-top:1px solid var(--rule);padding-top:12px}
    @media(max-width:560px){main{padding:16px}.metrics,.meta{gap:1em}th,td{padding:4px}tbody th small{display:block}}
    @media print{.panel{break-inside:avoid}body{background:white}main{padding:0}td{print-color-adjust:exact}}'
  html <- c('<!doctype html><html lang="en"><head><meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width,initial-scale=1"><title>Volume Atlas | Rolling analysis</title>',
            paste0('<style>', css, '</style></head><body><main>'),
            '<header>Volume Atlas <span>Rolling market analysis</span></header>',
            '<h1>Volume and daily price moves</h1>',
            '<p class="subtitle">How large were daily moves at different combinations of starting price and trading volume?</p>',
            sprintf('<div class="meta"><span>%s</span><span>Covered returns: %s to %s</span></div>',
                    html_text(source), windows$start[1], current$end),
            sprintf('<div class="metrics"><div><b>%d</b><span>Input prices</span></div><div><b>%d</b><span>Rolling windows</span></div><div><b>%d</b><span>Returns per window</span></div><div><b>%d</b><span>Step in observations</span></div></div>',
                    price_rows, nrow(windows), window, step),
            '<section class="panel"><h2>Typical absolute return</h2>',
            '<p>Each cell gives the median of the eligible window medians. Darker shades indicate larger daily moves.</p>',
            paste0('<div class="scroller">', heat_table(result$summary), '</div>'),
            '<p class="note">T1 has the lowest previous closes in its window and T6 the highest. Each count gives windows with at least three observations in that cell divided by all windows. A dash means no eligible windows.</p>',
            paste0('<p>', peak, '</p></section>'),
            '<section class="panel"><h2>Volume and move size over time</h2>',
            '<p>Pearson correlation between log(1 + volume) and absolute daily log return in each window.</p>',
            cor_chart(windows),
            sprintf('<p class="note">Window end dates run from left to right. Latest coefficient: <strong>%s</strong>. Constant series have an undefined coefficient and appear as gaps.</p></section>',
                    display_num(current$cor_absolute, 3)),
            '<footer><strong>Reading the results</strong><p>Returns are 100 times the change in log close between consecutive rows. Price sextiles and volume tertiles are recomputed in each window. Each eligible window receives equal weight. Overlapping windows share observations, and the associations describe the supplied sample.</p></footer>',
            '</main></body></html>')
  writeLines(enc2utf8(html), path, useBytes = TRUE)
}
