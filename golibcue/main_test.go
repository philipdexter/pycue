package main

import (
	"encoding/json"
	"reflect"
	"testing"
)

func run(t *testing.T, req request) any {
	t.Helper()
	value, err := execute(req)
	if err != nil {
		t.Fatal(err)
	}
	return value
}

func compileValue(t *testing.T, source string) uint64 {
	t.Helper()
	id := run(t, request{Op: "compile", Source: source}).(uint64)
	t.Cleanup(func() { run(t, request{Op: "release", ID: id}) })
	return id
}

func TestScalarOperations(t *testing.T) {
	for _, tc := range []struct {
		source string
		kind   string
		want   any
	}{
		{"true", "bool", true},
		{"9223372036854775808", "int", "9223372036854775808"},
		{"1.25", "float", 1.25},
		{`"a\u0000😀"`, "string", "a\x00😀"},
		{`'\xff\x00'`, "bytes", "/wA="},
		{"*2 | int", "int", "2"},
	} {
		t.Run(tc.source, func(t *testing.T) {
			t.Parallel()
			id := compileValue(t, tc.source)
			if got := run(t, request{Op: "kind", ID: id}); got != tc.kind {
				t.Fatalf("kind = %v, want %v", got, tc.kind)
			}
			if got := run(t, request{Op: tc.kind, ID: id}); got != tc.want {
				t.Fatalf("value = %v, want %v", got, tc.want)
			}
		})
	}
}

func TestFieldsAndElements(t *testing.T) {
	id := compileValue(t, `{"a.b": [1, 2], optional?: int, required!: int}`)
	if got := run(t, request{Op: "fields", ID: id}); !reflect.DeepEqual(got, []string{"a.b"}) {
		t.Fatalf("fields = %v", got)
	}
	list := run(t, request{Op: "field", ID: id, Field: "a.b"}).(uint64)
	defer run(t, request{Op: "release", ID: list})
	if got := run(t, request{Op: "length", ID: list}); got != 2 {
		t.Fatalf("length = %v", got)
	}
	child := run(t, request{Op: "element", ID: list, Index: 1}).(uint64)
	defer run(t, request{Op: "release", ID: child})
	run(t, request{Op: "release", ID: id})
	if got := run(t, request{Op: "format", ID: child}); got != "2" {
		t.Fatalf("child = %v", got)
	}
	if _, err := execute(request{Op: "kind", ID: id}); err == nil {
		t.Fatal("released handle still available")
	}
}

func TestUnification(t *testing.T) {
	schema := compileValue(t, "{a: <3}")
	good := compileValue(t, "{a: 2}")
	bad := compileValue(t, "{a: 4}")
	if got := run(t, request{Op: "unifies", ID: schema, Other: good}); got != true {
		t.Fatal("compatible values did not unify")
	}
	if got := run(t, request{Op: "unifies", ID: schema, Other: bad}); got != false {
		t.Fatal("conflicting values unified")
	}
	run(t, request{Op: "validate", ID: good})
	if got := run(t, request{Op: "kind", ID: compileValue(t, "int")}); got != "bottom" {
		t.Fatalf("constraint kind = %v", got)
	}
}

func TestErrors(t *testing.T) {
	id := compileValue(t, "int")
	for _, req := range []request{
		{Op: "compile", Source: "{a: 1, a: 2}"},
		{Op: "unifies", ID: id, Other: 0},
		{Op: "validate", ID: id},
		{Op: "int", ID: id},
		{Op: "fields", ID: id},
		{Op: "length", ID: id},
		{Op: "field", ID: id, Field: "missing"},
		{Op: "unknown", ID: id},
	} {
		if _, err := execute(req); err == nil {
			t.Errorf("%+v should fail", req)
		}
	}
	for _, data := range []string{`{`, `{"op":"kind","id":0}`} {
		var r response
		if err := json.Unmarshal(respond([]byte(data)), &r); err != nil || r.Error == "" {
			t.Fatalf("expected JSON error for %q: %+v, %v", data, r, err)
		}
	}
	var r response
	if err := json.Unmarshal(respond([]byte(`{"op":"release","id":0}`)), &r); err != nil || r.Error != "" {
		t.Fatalf("unexpected release error: %+v, %v", r, err)
	}
}
