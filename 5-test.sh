#!/usr/bin/env bash
# Usage: ./test.sh [base_url] [token]
B=${1:-http://localhost:8080}; T=${2:-}
post() { curl -s -m 60 -X POST "$B/run" -H "X-Runner-Token: $T" -H 'Content-Type: application/json' -d "$1"; }
echo "--- health"; curl -s -m 30 "$B/health"; echo
echo "--- C# top-level + record + LINQ"
post '{"language":"csharp","code":"using System;\nusing System.Linq;\nvar xs = new[]{(\"Ali\",90),(\"Mona\",75),(\"Omar\",88)};\nforeach (var s in xs.Where(x => x.Item2 > 80).OrderByDescending(x => x.Item2))\n    Console.WriteLine($\"{s.Item1} => {s.Item2}\");\nvar p = new Point(3,4);\nConsole.WriteLine($\"dist^2 = {p.X*p.X + p.Y*p.Y}\");\nrecord Point(int X, int Y);\n"}' | jq -c '{ok,stage,ms,compileMs,runMs,stdout,stderr}'
echo "--- C# stdin + async"
post '{"language":"csharp","stdin":"Mo Tech\n","code":"using System;\nusing System.Linq;\nusing System.Threading.Tasks;\nvar name = Console.ReadLine();\nawait Task.Delay(10);\nConsole.WriteLine($\"Hello {name}: {Enumerable.Range(1,5).Sum()}\");\n"}' | jq -c '{ok,stage,ms,stdout,stderr}'
echo "--- C# compile error"
post '{"language":"csharp","code":"Console.WriteLine(undefinedThing);\n"}' | jq -c '{ok,stage,ms,stderr}'
echo "--- GDScript extends Node"
post '{"language":"gdscript","code":"extends Node\n\nfunc _ready() -> void:\n\tvar scores := {\"Ali\": 90, \"Mona\": 75}\n\tfor n in scores:\n\t\tprint(\"%s => %d\" % [n, scores[n]])\n\tprint(\"Godot \", Engine.get_version_info().string)\n"}' | jq -c '{ok,stage,ms,stdout,stderr}'
echo "--- GDScript extends Node2D"
post '{"language":"gdscript","code":"extends Node2D\n\nfunc _ready() -> void:\n\tprint(\"len = \", Vector2(3,4).length())\n"}' | jq -c '{ok,stage,ms,stdout,stderr}'
echo "--- GDScript extends SceneTree"
post '{"language":"gdscript","code":"extends SceneTree\n\nfunc _init() -> void:\n\tvar t := 0\n\tfor i in range(1, 11):\n\t\tt += i\n\tprint(\"sum = \", t)\n\tquit()\n"}' | jq -c '{ok,stage,ms,stdout,stderr}'
echo "--- GDScript syntax error (fast)"
post '{"language":"gdscript","code":"extends Node\nfunc _ready():\n\tprint(undefined_var)\n"}' | jq -c '{ok,stage,ms,stderr}'
echo "--- timeout"
post '{"language":"csharp","code":"while(true){}\n"}' | jq -c '{ok,stage,ms,timedOut}'
