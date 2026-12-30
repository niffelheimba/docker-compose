// Run with: go run validate.go annotation-patches.json
// Uses only the standard library; no network or Grafana notifications.
package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"os"
	"strings"
	"text/template"
)

type Metric struct {
	Value  float64
	Labels map[string]string
}
type Data struct {
	Labels map[string]string
	Values map[string]Metric
}
type Patch struct {
	UID    string            `json:"uid"`
	Before map[string]string `json:"expected_annotations"`
	After  map[string]string `json:"annotations"`
	Fixed  map[string]string `json:"fixed_labels"`
}
type Document struct {
	Patches []Patch `json:"patches"`
}

func render(source string, data Data) (string, error) {
	t, err := template.New("annotation").Option("missingkey=zero").Parse(
		"{{ $labels := .Labels }}{{ $values := .Values }}" + source)
	if err != nil {
		return "", err
	}
	var out bytes.Buffer
	err = t.Execute(&out, data)
	return out.String(), err
}

func main() {
	if len(os.Args) != 2 {
		panic("usage: validate.go annotation-patches.json")
	}
	raw, err := os.ReadFile(os.Args[1])
	if err != nil {
		panic(err)
	}
	var doc Document
	if err := json.Unmarshal(raw, &doc); err != nil {
		panic(err)
	}
	labels := map[string]string{}
	for _, key := range []string{"host", "resource", "container", "compose_project", "component", "reason", "check", "group", "kuma_id", "name", "job_name", "device"} {
		labels[key] = "known-" + key
	}
	fixtures := []Data{
		{Labels: map[string]string{}, Values: map[string]Metric{}},
		{Labels: labels, Values: map[string]Metric{"A": {Value: 1}}},
		{Labels: labels, Values: map[string]Metric{"B": {Value: 0}}},
		{Labels: labels, Values: map[string]Metric{"B": {Value: 12.5}}},
	}
	count := 0
	for _, patch := range doc.Patches {
		for field, text := range patch.After {
			for i, fixture := range fixtures {
				currentLabels := map[string]string{}
				for key, value := range fixture.Labels {
					currentLabels[key] = value
				}
				// Full-context cases model the actual fixed rule labels too.
				if i > 0 {
					for key, value := range patch.Fixed {
						currentLabels[key] = value
					}
				}
				fixture.Labels = currentLabels
				got, err := render(text, fixture)
				if err != nil {
					panic(fmt.Sprintf("%s/%s fixture %d: %v", patch.UID, field, i, err))
				}
				if strings.Contains(got, "<no value>") || strings.Contains(got, "[no value]") || strings.Contains(got, "%!") {
					panic(fmt.Sprintf("unrendered annotation %s/%s fixture %d", patch.UID, field, i))
				}
				if strings.Contains(patch.Before[field], "$values.B.Value") && i < 2 && !strings.Contains(got, "unavailable") {
					panic(fmt.Sprintf("missing measurement disguised as value: %s/%s", patch.UID, field))
				}
				if strings.Contains(patch.Before[field], "$values.B.Value") && i >= 2 && strings.Contains(got, "unavailable") {
					panic(fmt.Sprintf("present measurement not rendered: %s/%s", patch.UID, field))
				}
				if i >= 2 {
					original, originalErr := render(patch.Before[field], fixture)
					if originalErr != nil || original != got {
						panic(fmt.Sprintf("changed populated annotation: %s/%s", patch.UID, field))
					}
				}
				count++
			}
		}
	}
	// Pin the original failure: configured rule labels are absent from query labels.
	original, _ := render("Health telemetry missing from {{ $labels.host }}", fixtures[0])
	if original == "Health telemetry missing from nl10-vm-multi-01" {
		panic("invalid missing-label fixture")
	}
	for _, p := range doc.Patches {
		if p.UID == "sec-journal-multi" {
			got, err := render(p.After["summary"], fixtures[0])
			if err != nil || got != "Health telemetry missing from nl10-vm-multi-01" {
				panic("fixed-host regression")
			}
		}
	}
	fmt.Printf("Validated %d renders across %d rules: empty labels, missing ref, zero and nonzero measurements\n", count, len(doc.Patches))
}
