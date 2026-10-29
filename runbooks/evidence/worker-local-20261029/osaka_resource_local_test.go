//go:build integration

package app

// Local-only resource experiment. Production server is a separate child process;
// fixtures, HTTP load generators and simulated Connector responses stay here.
import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"github.com/google/uuid"
	"github.com/ktcloud4-SL/labbit-app/internal/connector/protocol"
	"github.com/ktcloud4-SL/labbit-app/internal/postgres/postgrestest"
	"github.com/ktcloud4-SL/labbit-app/internal/server/labexecution/labexecutiontest"
	"github.com/ktcloud4-SL/labbit-app/internal/server/terminal/terminaltest"
	"io"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

func TestOsakaLocalResource(t *testing.T) {
	roles := "api,realtime,worker"
	if path := os.Getenv("OSAKA_BACKEND_PROFILE"); path != "" {
		data, err := os.ReadFile(path)
		if err != nil {
			t.Fatal(err)
		}
		var profile struct {
			Spec struct {
				Strategy struct{ Type string }
				Template struct {
					Spec struct {
						Containers []struct {
							Env       []struct{ Name, Value string }
							Resources struct {
								Requests map[string]string
								Limits   map[string]string
							}
						}
					}
				}
			}
		}
		if err := json.Unmarshal(data, &profile); err != nil {
			t.Fatal(err)
		}
		if profile.Spec.Strategy.Type != "Recreate" || len(profile.Spec.Template.Spec.Containers) != 1 {
			t.Fatal("unexpected rendered Backend profile")
		}
		container := profile.Spec.Template.Spec.Containers[0]
		roles = ""
		for _, entry := range container.Env {
			if entry.Name == "LABBIT_RUNTIME_ROLES" {
				roles = entry.Value
			}
		}
		if roles != "api,realtime,worker" || container.Resources.Requests["cpu"] != "1000m" || container.Resources.Requests["memory"] != "384Mi" || container.Resources.Limits["memory"] != "512Mi" {
			t.Fatal("rendered active resources/roles mismatch")
		}
		fmt.Println("OSAKA_PROFILE strategy=Recreate cpu_request=1000m memory_request=384Mi memory_limit=512Mi roles=" + roles)
	}
	dsn := postgrestest.NewDatabase(t)
	postgrestest.Migrate(t, dsn, loadEmbeddedMigrations(t))
	db := postgrestest.Connect(t, dsn)
	seedUser(t, dsn)
	type entry struct {
		f                  *labexecutiontest.Fixture
		cookie, credential string
	}
	entries := []entry{}
	for range 24 {
		f := labexecutiontest.New(t, db)
		credential := "local-only-" + uuid.NewString()
		hash := sha256.Sum256([]byte(credential))
		labexecutiontest.Exec(t, db, `INSERT INTO connector_credentials(id,connector_id,credential_hash) VALUES($1,$2,$3)`, uuid.New(), f.ConnectorID, hash[:])
		entries = append(entries, entry{f, "__Host-labbit-session=" + terminaltest.LoginSession(t, db, f.InstructorID), credential})
	}
	appAddr, adminAddr := freeAddr(t), freeAddr(t)
	file := filepath.Join(t.TempDir(), "dsn")
	if err := os.WriteFile(file, []byte(dsn), 0600); err != nil {
		t.Fatal(err)
	}
	cmd := exec.Command(os.Getenv("OSAKA_SERVER_BINARY"))
	cmd.Env = append(os.Environ(), "GOMAXPROCS=2", "LABBIT_ENVIRONMENT=development", "LABBIT_RUNTIME_ROLES="+roles, "LABBIT_HTTP_ADDR="+appAddr, "LABBIT_ADMIN_ADDR="+adminAddr, "LABBIT_DATABASE_DSN_FILE="+file, "LABBIT_PUBLIC_ORIGIN="+publicOrigin, "LABBIT_LOG_LEVEL=error")
	cmd.Stdout = io.Discard
	cmd.Stderr = io.Discard
	if err := cmd.Start(); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = cmd.Process.Kill(); _ = cmd.Wait() })
	fmt.Printf("OSAKA_BACKEND_PID=%d\n", cmd.Process.Pid)
	appURL := "http://" + appAddr
	waitForStatus(t, "http://"+adminAddr+"/readyz", 200)
	ctx, cancel := context.WithCancel(t.Context())
	defer cancel()
	var completed, errorsCount, inflight, maxInflight, gets, logins atomic.Int64
	var wg sync.WaitGroup
	operationIDs := []string{}
	for _, e := range entries {
		client := newConnectorClient(appURL, e.credential)
		if err := client.Dial(ctx); err != nil {
			t.Fatal(err)
		}
		if _, err := client.SendHello(ctx); err != nil {
			t.Fatal(err)
		}
		t.Cleanup(func() { _ = client.Close() })
		wg.Go(func() {
			for {
				var msg protocol.OperationCommandMessage
				if err := client.Conn().ReadJSON(&msg); err != nil {
					return
				}
				if msg.Type != "OPERATION_COMMAND" {
					continue
				}
				n := inflight.Add(1)
				for old := maxInflight.Load(); n > old && !maxInflight.CompareAndSwap(old, n); old = maxInflight.Load() {
				}
				select {
				case <-ctx.Done():
					return
				case <-time.After(1500 * time.Millisecond):
				}
				resources := []protocol.ProviderResourceResult{}
				for _, vm := range msg.Payload.CreationSnapshot.VMs {
					resources = append(resources, protocol.ProviderResourceResult{ProviderResourceRef: protocol.ProviderResourceRef{ResourceType: "SERVER", ProviderID: "local-" + msg.LabInstanceID + vm.VMKey, LogicalName: vm.VMKey, Generation: msg.Generation}, ObservedState: "ACTIVE"})
				}
				result := protocol.OperationResultMessage{BaseEnvelope: protocol.BaseEnvelope{Type: "OPERATION_RESULT", MessageID: uuid.NewString(), ReplyToMessageID: msg.MessageID, SentAt: time.Now(), OperationID: msg.OperationID, LabInstanceID: msg.LabInstanceID, Generation: msg.Generation}, Payload: protocol.OperationResultPayload{Outcome: "SUCCEEDED", ProviderResources: resources}}
				if err := client.SendMessage(ctx, result); err != nil {
					errorsCount.Add(1)
				} else {
					completed.Add(1)
				}
				inflight.Add(-1)
			}
		})
		body := fmt.Sprintf(`{"labSpecId":%q,"targetStudentIds":[%q,%q]}`, e.f.LabSpecID, e.f.StudentAID, e.f.StudentBID)
		response := send(t, "POST", appURL+"/api/v1/classes/"+e.f.ClassID.String()+"/lab-executions", body, map[string]string{"Cookie": e.cookie, "Origin": publicOrigin, "Content-Type": "application/json", "Idempotency-Key": uuid.NewString()})
		if response.status != 202 {
			t.Fatalf("registration status=%d", response.status)
		}
		var accepted struct{ OperationID string }
		if err := json.Unmarshal([]byte(response.body), &accepted); err != nil {
			t.Fatal(err)
		}
		operationIDs = append(operationIDs, accepted.OperationID)
	}
	fmt.Println("OSAKA_LOAD_START")
	// Four authenticated read streams at 25 requests/s each; four login streams
	// at up to one request/s each. Successful logins exercise real Argon2 + DB.
	client := &http.Client{Timeout: 5 * time.Second}
	var loads sync.WaitGroup
	loginStreams := 4
	if n, err := strconv.Atoi(os.Getenv("OSAKA_LOGIN_STREAMS")); err == nil && n > 0 {
		loginStreams = n
	}
	for range 4 {
		loads.Go(func() {
			ticker := time.NewTicker(40 * time.Millisecond)
			defer ticker.Stop()
			for {
				select {
				case <-ctx.Done():
					return
				case <-ticker.C:
				}
				req, _ := http.NewRequestWithContext(ctx, "GET", appURL+"/api/v1/operations/"+operationIDs[0], nil)
				req.Header.Set("Cookie", entries[0].cookie)
				resp, err := client.Do(req)
				if err != nil {
					if ctx.Err() == nil {
						errorsCount.Add(1)
					}
					continue
				}
				io.Copy(io.Discard, resp.Body)
				resp.Body.Close()
				if resp.StatusCode != 200 {
					errorsCount.Add(1)
				} else {
					gets.Add(1)
				}
			}
		})
	}
	for range loginStreams {
		loads.Go(func() {
			ticker := time.NewTicker(time.Second)
			defer ticker.Stop()
			for {
				select {
				case <-ctx.Done():
					return
				case <-ticker.C:
				}
				req, _ := http.NewRequestWithContext(ctx, "POST", appURL+"/api/v1/auth/login", strings.NewReader(loginJSON("alice", e2ePassword)))
				req.Header.Set("Origin", publicOrigin)
				req.Header.Set("Content-Type", "application/json")
				resp, err := client.Do(req)
				if err != nil {
					if ctx.Err() == nil {
						errorsCount.Add(1)
					}
					continue
				}
				io.Copy(io.Discard, resp.Body)
				resp.Body.Close()
				if resp.StatusCode != 204 {
					errorsCount.Add(1)
				} else {
					logins.Add(1)
				}
			}
		})
	}
	time.Sleep(60 * time.Second)
	cancel()
	loads.Wait()
	var succeeded int
	if err := db.QueryRow(t.Context(), `SELECT count(*) FROM operations WHERE status='SUCCEEDED'`).Scan(&succeeded); err != nil {
		t.Fatal(err)
	}
	fmt.Printf("OSAKA_RESULT completed_items=%d succeeded_operations=%d max_worker_inflight=%d get_ok=%d login_ok=%d errors=%d\n", completed.Load(), succeeded, maxInflight.Load(), gets.Load(), logins.Load(), errorsCount.Load())
	if completed.Load() != 72 || succeeded != 24 || maxInflight.Load() != 4 || errorsCount.Load() != 0 {
		t.Fatal("load correctness check failed")
	}
	// Reader goroutines are closed by client cleanups; no provider mutation exists.
}
