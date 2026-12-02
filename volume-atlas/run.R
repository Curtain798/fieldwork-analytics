script_path <- sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE)[1])
here <- dirname(normalizePath(script_path))
source(file.path(here, "atlas.R"))
source(file.path(here, "report.R"))

usage <- paste("Rscript volume-atlas/run.R [--input CSV] [--out DIRECTORY]",
               "                         [--window 90] [--step 15]", sep = "\n")

run <- function(args) {
  if (identical(args, "--help") || identical(args, "-h")) {
    cat(usage, "\n")
    return(invisible(NULL))
  }
  example <- file.path(here, "examples", "market.csv")
  opts <- list(input = example, out = "volume-report", window = "90", step = "15")
  if (length(args) %% 2 != 0) stop(usage, call. = FALSE)
  if (length(args)) {
    keys <- args[seq(1, length(args), 2)]
    if (anyDuplicated(keys) || !all(keys %in% paste0("--", names(opts)))) stop(usage, call. = FALSE)
    opts[substring(keys, 3)] <- as.list(args[seq(2, length(args), 2)])
  }
  window <- suppressWarnings(as.numeric(opts$window))
  step <- suppressWarnings(as.numeric(opts$step))
  market <- read_market(opts$input)
  result <- atlas(market, window, step)
  target <- opts$out
  outputs <- c("windows.csv", "tiers.csv", "cells.csv", "summary.csv", "index.html", ".volume-atlas")
  existing <- dir.exists(target)
  if (existing) {
    contents <- list.files(target, all.files = TRUE, no.. = TRUE)
    owned <- identical(sort(contents), sort(outputs)) &&
      identical(readLines(file.path(target, ".volume-atlas"), warn = FALSE), "Volume Atlas report v1")
    if (length(contents) && !owned) stop("Choose an empty directory or a previous Volume Atlas report.", call. = FALSE)
  }
  parent <- dirname(target)
  if (!dir.exists(parent) && !dir.create(parent, recursive = TRUE)) stop("Cannot create output parent directory.")
  parent <- normalizePath(parent)
  stage <- tempfile("atlas-stage-", tmpdir = parent)
  if (!dir.create(stage)) stop("Cannot stage report.")
  on.exit(if (dir.exists(stage)) unlink(stage, recursive = TRUE), add = TRUE)
  for (name in names(result)) {
    write.csv(result[[name]], file.path(stage, paste0(name, ".csv")), row.names = FALSE, na = "")
  }
  label <- if (identical(normalizePath(opts$input), normalizePath(example))) {
    "Bundled synthetic series"
  } else {
    paste("Input:", basename(opts$input))
  }
  write_report(result, file.path(stage, "index.html"), label, nrow(market), window, step)
  writeLines("Volume Atlas report v1", file.path(stage, ".volume-atlas"))
  if (existing) {
    if (normalizePath(target) == normalizePath(".")) stop("Use a dedicated output directory.", call. = FALSE)
    previous <- tempfile("atlas-previous-", tmpdir = parent)
    if (!file.rename(target, previous)) stop("Could not move existing output. Close files in that directory and retry.")
    if (!file.rename(stage, target)) {
      if (!file.rename(previous, target)) stop("Previous report retained at ", previous)
      stop("Could not install report. Previous output restored.")
    }
    unlink(previous, recursive = TRUE)
  } else if (!file.rename(stage, target)) {
    stop("Could not install the report in the requested output directory.")
  }
  cat(sprintf("Wrote %d windows and %d tier-volume cells to %s\n",
              nrow(result$windows), nrow(result$cells), file.path(target, "index.html")))
}

tryCatch(run(commandArgs(TRUE)), error = function(e) {
  message("Volume Atlas: ", conditionMessage(e))
  quit(status = 1)
})
