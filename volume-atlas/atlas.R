# One instrument, sorted trading observations, and contemporaneous daily associations.
read_market <- function(path) {
  rows <- read.csv(path, colClasses = "character", check.names = FALSE,
                   na.strings = c("", "NA"), strip.white = TRUE, fileEncoding = "UTF-8-BOM")
  required <- c("date", "close", "volume")
  if (anyDuplicated(names(rows)) || !all(required %in% names(rows))) {
    stop("CSV must have unique headers and include date, close and volume.", call. = FALSE)
  }
  date <- as.Date(rows$date, format = "%Y-%m-%d")
  if (anyNA(date) || any(format(date, "%Y-%m-%d") != rows$date) || anyDuplicated(date)) {
    stop("Dates must be unique and use YYYY-MM-DD.", call. = FALSE)
  }
  close <- suppressWarnings(as.numeric(rows$close))
  volume <- suppressWarnings(as.numeric(rows$volume))
  if (any(!is.finite(close) | close <= 0) || any(!is.finite(volume) | volume < 0)) {
    stop("close must be positive and volume nonnegative; both must be finite.", call. = FALSE)
  }
  data.frame(date, close, volume)[order(date), , drop = FALSE]
}

# The common lower-bin rule keeps equal values together, even if some bins are empty.
quantile_bins <- function(values, fractions) {
  cuts <- as.numeric(quantile(values, fractions, names = FALSE, type = 7))
  bin <- vapply(values, function(x) 1L + sum(x > cuts), integer(1))
  list(bin = bin, cuts = cuts)
}

association <- function(x, y) {
  if (length(x) < 3L || length(unique(x)) < 2L || length(unique(y)) < 2L) return(NA_real_)
  cor(x, y)
}

window_stats <- function(rows, index) {
  price <- quantile_bins(rows$previous_close, (1:5) / 6)
  volume <- quantile_bins(rows$volume, (1:2) / 3)
  key <- data.frame(window = index, start = rows$date[1], end = tail(rows$date, 1))
  by_tier <- lapply(1:6, function(tier) {
    in_tier <- price$bin == tier
    x <- log1p(rows$volume[in_tier])
    y <- rows$return_pct[in_tier]
    data.frame(key, tier, observations = length(y),
               cor_signed = association(x, y), cor_absolute = association(x, abs(y)))
  })
  by_cell <- lapply(1:6, function(tier) {
    do.call(rbind, lapply(1:3, function(i) {
      moves <- abs(rows$return_pct[price$bin == tier & volume$bin == i])
      data.frame(key, tier, volume_band = c("low", "middle", "high")[i],
                 observations = length(moves),
                 median_abs_return_pct = if (length(moves) >= 3L) median(moves) else NA_real_)
    }))
  })
  all_x <- log1p(rows$volume)
  all_y <- rows$return_pct
  cuts <- as.data.frame(as.list(setNames(price$cuts, paste0("price_q", 1:5, "_of_6"))))
  list(windows = data.frame(key, observations = nrow(rows), cuts,
                            volume_q1_of_3 = volume$cuts[1], volume_q2_of_3 = volume$cuts[2],
                            cor_signed = association(all_x, all_y), cor_absolute = association(all_x, abs(all_y))),
       tiers = do.call(rbind, by_tier), cells = do.call(rbind, by_cell))
}

atlas <- function(market, window = 90L, step = 15L) {
  for (value in list(window, step)) {
    if (length(value) != 1L || !is.numeric(value) || !is.finite(value) || value != floor(value) ||
        value < 1 || value > .Machine$integer.max) stop("window and step must be positive integers.", call. = FALSE)
  }
  if (window < 3L || nrow(market) <= window) {
    stop("Use a window >= 3 and provide at least window + 1 price rows.", call. = FALSE)
  }
  n <- nrow(market)
  rows <- data.frame(date = market$date[-1L], previous_close = market$close[-n],
                     volume = market$volume[-1L], return_pct = 100 * diff(log(market$close)))
  starts <- seq.int(1L, nrow(rows) - window + 1L, by = step)
  stats <- lapply(seq_along(starts), function(i) {
    window_stats(rows[seq.int(starts[i], length.out = window), , drop = FALSE], i)
  })
  result <- lapply(names(stats[[1]]), function(name) do.call(rbind, lapply(stats, `[[`, name)))
  names(result) <- names(stats[[1]])
  cells <- result$cells
  keys <- unique(cells[c("tier", "volume_band")])
  result$summary <- do.call(rbind, lapply(seq_len(nrow(keys)), function(i) {
    key <- keys[i, , drop = FALSE]
    values <- cells$median_abs_return_pct[cells$tier == key$tier & cells$volume_band == key$volume_band]
    valid <- values[is.finite(values)]
    data.frame(key, usable_windows = length(valid), total_windows = length(values),
               median_of_window_medians_pct = if (length(valid)) median(valid) else NA_real_)
  }))
  result
}
