for f in tests/proposals/*.json; do
  echo "== $f"; python contract.py "$f"; echo "exit $?"
done

