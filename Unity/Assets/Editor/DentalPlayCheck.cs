using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

// Batch-only smoke test against tools/check_unity.py and its disposable coordinator.
public static class DentalPlayCheck
{
    const string Flag = "DentaVerse.PlayCheck";
    static double deadline;

    public static void Run()
    {
        if (!Application.isBatchMode || System.Environment.GetEnvironmentVariable("DV_UNITY_CHECK") != "1")
            throw new System.Exception("Use tools/check_unity.py");
        DentalSetup.Sync();
        DentalSetup.Verify();
        EditorSceneManager.OpenScene("Assets/DentaVerse.unity");
        SessionState.SetBool(Flag, true);
        EditorApplication.EnterPlaymode();
    }

    [InitializeOnLoadMethod]
    static void Watch()
    {
        if (!SessionState.GetBool(Flag, false)) return;
        deadline = EditorApplication.timeSinceStartup + 30;
        EditorApplication.update += Verify;
    }

    static void Verify()
    {
        if (EditorApplication.timeSinceStartup > deadline)
        {
            Debug.LogError("Timed out waiting for synthetic selection");
            EditorApplication.Exit(1);
        }
        if (!EditorApplication.isPlaying) return;
        var pivot = GameObject.Find("DentaVerse/Specimen");
        if (!pivot || !pivot.GetComponentInChildren<Renderer>()) return;
        var t = pivot.transform;
        if (!Mathf.Approximately(t.localScale.y, 1.25f) || t.localScale.x >= 0) return;
        if (!t.GetChild(0).GetChild(0).name.StartsWith("maxillary_canine")) return;
        var display = pivot.GetComponentInParent<DentalDisplay>();
        var marker = new GameObject("Synthetic marker").transform;
        display.UseMarker(marker, false);
        bool hidden = !pivot.activeInHierarchy;
        display.UseMarker(marker, true);
        bool found = pivot.activeInHierarchy && t.parent == marker;
        display.UseMarker(marker, false);
        if (!hidden || !found || pivot.activeInHierarchy)
        {
            Debug.LogError("Marker visibility check failed");
            EditorApplication.Exit(1);
            return;
        }
        Debug.Log("Synthetic marker loss and recovery passed");
        SessionState.SetBool(Flag, false);
        Debug.Log("DENTAVERSE_PLAY_OK selected canine, mirror and zoom received");
        EditorApplication.Exit(0);
    }
}
