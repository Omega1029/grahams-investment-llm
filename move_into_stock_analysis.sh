for d in [A-Z]*; do
    [ "$d" = "StockAnalysis" ] && continue
    rsync -av "$d"/ "StockAnalysis/$d"/
    rm -r "$d"
done
