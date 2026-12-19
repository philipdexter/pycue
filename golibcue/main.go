package main

/*
#include <stdlib.h>
*/
import "C"

import (
	"encoding/base64"
	"encoding/json"
	"fmt"
	"sync"
	"unsafe"

	"cuelang.org/go/cue"
	"cuelang.org/go/cue/cuecontext"
	"cuelang.org/go/cue/format"
)

// A single context allows separately compiled values to be unified. Serialize
// evaluation as well as registry access: ctypes can call Go from many threads.
var (
	mu     sync.Mutex
	ctx    = cuecontext.New()
	nextID uint64
	values = make(map[uint64]cue.Value)
)

type request struct {
	Op     string `json:"op"`
	ID     uint64 `json:"id"`
	Other  uint64 `json:"other"`
	Source string `json:"source"`
	Field  string `json:"field"`
	Index  int    `json:"index"`
}

type response struct {
	Value any    `json:"value"`
	Error string `json:"error,omitempty"`
}

func store(v cue.Value) uint64 {
	nextID++
	values[nextID] = v
	return nextID
}

func execute(req request) (any, error) {
	mu.Lock()
	defer mu.Unlock()

	switch req.Op {
	case "compile":
		v := ctx.CompileString(req.Source)
		if err := v.Validate(); err != nil {
			return nil, err
		}
		return store(v), nil
	case "release":
		delete(values, req.ID)
		return nil, nil
	}

	v, ok := values[req.ID]
	if !ok {
		return nil, fmt.Errorf("invalid CUE value handle %d", req.ID)
	}

	switch req.Op {
	case "unifies":
		other, ok := values[req.Other]
		if !ok {
			return nil, fmt.Errorf("invalid CUE value handle %d", req.Other)
		}
		return v.Unify(other).Validate() == nil, nil
	case "validate":
		return nil, v.Validate(cue.Concrete(true))
	case "format":
		data, err := format.Node(v.Syntax())
		return string(data), err
	}

	// Select defaults for data access while retaining the original value for unification.
	v, _ = v.Default()
	switch req.Op {
	case "kind":
		if v.Kind() == cue.BottomKind {
			return "bottom", nil
		}
		return v.Kind().String(), nil
	case "bool":
		return v.Bool()
	case "int":
		i, err := v.Int(nil)
		if err != nil {
			return nil, err
		}
		return i.String(), nil
	case "float":
		return v.Float64()
	case "string":
		return v.String()
	case "bytes":
		data, err := v.Bytes()
		return base64.StdEncoding.EncodeToString(data), err
	case "fields":
		iter, err := v.Fields(cue.Optional(true))
		if err != nil {
			return nil, err
		}
		fields := []string{}
		for iter.Next() {
			if !iter.Selector().IsConstraint() {
				fields = append(fields, iter.Selector().Unquoted())
			}
		}
		return fields, nil
	case "length":
		iter, err := v.List()
		if err != nil {
			return nil, err
		}
		length := 0
		for iter.Next() {
			length++
		}
		return length, nil
	case "field", "element":
		var selector cue.Selector
		if req.Op == "field" {
			selector = cue.Str(req.Field)
		} else {
			selector = cue.Index(req.Index)
		}
		child := v.LookupPath(cue.MakePath(selector))
		if err := child.Err(); err != nil {
			return nil, err
		}
		return store(child), nil
	default:
		return nil, fmt.Errorf("unknown CUE operation %q", req.Op)
	}
}

func respond(data []byte) []byte {
	var req request
	var result response
	if err := json.Unmarshal(data, &req); err != nil {
		result.Error = err.Error()
	} else {
		value, err := execute(req)
		if err != nil {
			result.Error = err.Error()
		} else {
			result.Value = value
		}
	}
	encoded, err := json.Marshal(result)
	if err != nil {
		encoded, _ = json.Marshal(response{Error: err.Error()})
	}
	return encoded
}

//export CueCall
func CueCall(data *C.char) *C.char {
	return C.CString(string(respond([]byte(C.GoString(data)))))
}

//export CueFree
func CueFree(data *C.char) {
	C.free(unsafe.Pointer(data))
}

func main() {}
