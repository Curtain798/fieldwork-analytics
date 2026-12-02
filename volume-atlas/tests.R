script_path <- sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE)[1])
here <- dirname(normalizePath(script_path))
source(file.path(here, "atlas.R"))
source(file.path(here, "report.R"))

fails <- function(expr) inherits(try(force(expr), silent = TRUE), "try-error")
model <- read_market(file.path(here, "examples", "market.csv"))
result <- atlas(model)
stopifnot(nrow(model) == 361, nrow(result$windows) == 19, nrow(result$tiers) == 114,
          nrow(result$cells) == 342, nrow(result$summary) == 18,
          all(tapply(result$cells$observations, result$cells$window, sum) == 90),
          all(tapply(result$tiers$observations, result$tiers$window, sum) == 90))
first <- model[1:91, ]
expected <- cor(log1p(first$volume[-1]), abs(100 * diff(log(first$close))))
stopifnot(isTRUE(all.equal(expected, result$windows$cor_absolute[1])),
          result$windows$start[1] == model$date[2], result$windows$end[1] == model$date[91])
more <- model
more$volume[92:nrow(more)] <- 0
stopifnot(identical(atlas(more)$windows[1, ], result$windows[1, ]))
one <- atlas(model[1:92, ], window = 90, step = 15)
stopifnot(nrow(one$windows) == 1, one$windows$end == model$date[91])

ties <- data.frame(date = as.Date("2024-01-01") + 0:12, close = 100, volume = 0)
flat <- atlas(ties, window = 12L)
stopifnot(all(quantile_bins(c(1, 2, 2, 3), .5)$bin == c(1, 1, 1, 2)),
          is.na(flat$windows$cor_absolute), flat$cells$observations[1] == 12,
          flat$cells$median_abs_return_pct[1] == 0, all(flat$cells$observations[-1] == 0),
          all(is.na(flat$cells$median_abs_return_pct[-1])),
          all(flat$summary$usable_windows[-1] == 0))
tiny <- atlas(model[1:4, ], window = 3)
stopifnot(all(is.na(tiny$cells$median_abs_return_pct)), fails(atlas(model, 2)), fails(atlas(model, 361)),
          fails(atlas(model, step = 0)), fails(atlas(model, window = 4.2)))

fixture <- tempfile(fileext = ".csv")
writeLines(c("date,close,volume", "2023-01-04,3,0", "2023-01-02,2,1"), fixture)
stopifnot(identical(read_market(fixture)$close, c(2, 3)))
for (record in c("2023-01-02,0,1", "2023-01-02,2,-1", "2023-01-02,no,1",
                 "2023-02-31,2,1", "2023-1-2,2,1", "2023-01-02,Inf,1")) {
  writeLines(c("date,close,volume", record), fixture)
  stopifnot(fails(read_market(fixture)))
}
writeLines(c("date,close,volume", "2023-01-02,2,1", "2023-01-02,3,4"), fixture)
stopifnot(fails(read_market(fixture)))
writeLines(c("date,close,close,volume", "2023-01-02,2,2,1"), fixture)
stopifnot(fails(read_market(fixture)))
stopifnot(identical(html_text("<X&Y>"), "&lt;X&amp;Y&gt;"))
write_report(flat, tempfile(), "Tie example", 13, 12, 15)
write_report(tiny, tempfile(), "Sparse example", 4, 3, 15)

rscript <- file.path(R.home("bin"), if (.Platform$OS.type == "windows") "Rscript.exe" else "Rscript")
cli <- function(args) {
  suppressWarnings(system2(rscript, c("--vanilla", shQuote(file.path(here, "run.R")), args),
                           stdout = TRUE, stderr = TRUE))
}
out <- tempfile("volume-atlas-smoke-")
stopifnot(is.null(attr(cli(c("--out", shQuote(out))), "status")))
files <- list.files(out, all.files = TRUE, full.names = TRUE, no.. = TRUE)
hashes <- tools::md5sum(files)
stopifnot(length(hashes) == 6, is.null(attr(cli(c("--out", shQuote(out))), "status")),
          identical(hashes, tools::md5sum(files)))
stopifnot(attr(cli(c("--out", shQuote(out), "--window", "1000")), "status") != 0,
          identical(hashes, tools::md5sum(files)))
unowned <- file.path(out, "keep.txt")
writeLines("keep me", unowned)
stopifnot(attr(cli(c("--out", shQuote(out))), "status") != 0,
          identical(readLines(unowned), "keep me"))
cat("Volume Atlas checks passed (quantiles, rolling bounds, missing cells, input validation and CLI reruns).\n")
