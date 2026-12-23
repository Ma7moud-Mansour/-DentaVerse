using System;
using System.Collections;
using UnityEngine;
using UnityEngine.Networking;

// Only the geometry projection is requested, never the learner's full state.
public sealed class DentalDisplay : MonoBehaviour
{
    [Serializable]
    public class View
    {
        public bool visible, mirror;
        public string model, label, layer;
        public float pitch, yaw, roll, zoom;
    }

    string Endpoint {
        get {
#if UNITY_EDITOR
            if (Application.isBatchMode && Environment.GetEnvironmentVariable("DV_UNITY_CHECK") == "1")
                return "http://127.0.0.1:8029/api/unity/specimen";
#endif
            return "http://127.0.0.1:8000/api/unity/specimen";
        }
    }
    Transform pivot;
    string current, activeLayer;
    Renderer[] tissues;

    public static void ApplyLayer(Renderer[] parts, string layer)
    {
        foreach (var part in parts)
            part.enabled = layer == "surface"
                ? part.name == "T36_Enamel" || part.name == "T36_Cementum"
                : string.Equals(part.name, "T36_" + layer, StringComparison.OrdinalIgnoreCase);
    }

    string message = "Connecting to DentaVerse";
    bool tracking, visible;
    public bool MarkerMode { get; private set; }

    public void UseMarker(Transform marker, bool tracked)
    {
        MarkerMode = true;
        tracking = tracked;
        if (!pivot) return;
        pivot.SetParent(marker, false);
        pivot.localPosition = Vector3.up * 0.09f;
        pivot.gameObject.SetActive(visible && tracked);
    }

    void Awake()
    {
        pivot = new GameObject("Specimen").transform;
        pivot.SetParent(transform, false);
    }

    IEnumerator Start()
    {
        while (true)
        {
            using (var request = UnityWebRequest.Get(Endpoint))
            {
                request.timeout = 2;
                request.redirectLimit = 0;
                yield return request.SendWebRequest();
                try
                {
                    if (request.result == UnityWebRequest.Result.Success)
                        Show(JsonUtility.FromJson<View>(request.downloadHandler.text));
                    else Hide("Start DentaVerse on this computer");
                }
                catch (Exception ex) { Hide("Invalid display data"); Debug.LogException(ex); }
            }
            yield return new WaitForSecondsRealtime(.15f);
        }
    }

    void Hide(string reason)
    {
        visible = false;
        pivot.gameObject.SetActive(false);
        message = reason;
    }

    public static GameObject Prepare(GameObject asset)
    {
        var root = new GameObject("Crown aligned");
        var mesh = Instantiate(asset, root.transform, false);
        // glTFast converts handedness. Match the web viewer's crown-up rotation.
        mesh.transform.localRotation = Quaternion.Euler(asset.name == "Tooth_36" ? 0 : 180, 180, 0) * mesh.transform.localRotation;
        var parts = root.GetComponentsInChildren<Renderer>();
        if (parts.Length == 0) throw new InvalidOperationException("Empty model");
        var bounds = parts[0].bounds;
        foreach (var part in parts) bounds.Encapsulate(part.bounds);
        if (bounds.size.y < 1e-6f) throw new InvalidOperationException("Empty bounds");
        mesh.transform.position -= bounds.center;
        root.transform.localScale = Vector3.one / bounds.size.y;
        return root;
    }

    public void Show(View view)
    {
        if (view == null || !view.visible) { Hide("Open or resume an isolated specimen"); return; }
        if (current != view.model)
        {
            var asset = Resources.Load<GameObject>("Teeth/" + view.model);
            if (!asset) { Hide("Run DentaVerse > Sync dental assets"); return; }
            var next = Prepare(asset);
            foreach (Transform child in pivot) Destroy(child.gameObject);
            next.transform.SetParent(pivot, false);
            current = view.model;
            tissues = current == "Tooth_36" ? next.GetComponentsInChildren<Renderer>() : null;
            activeLayer = null;
        }
        var layer = view.layer ?? "surface";
        if (tissues != null && activeLayer != layer)
        {
            ApplyLayer(tissues, layer);
            activeLayer = layer;
        }
        var size = Mathf.Clamp(view.zoom, .6f, 1.8f) * (MarkerMode ? .08f : 1f);
        pivot.localScale = new Vector3(view.mirror ? -size : size, size, size);
        pivot.localRotation = Quaternion.AngleAxis(-view.pitch, Vector3.right)
            * Quaternion.AngleAxis(-view.yaw, Vector3.up) * Quaternion.AngleAxis(view.roll, Vector3.forward);
        visible = true;
        pivot.gameObject.SetActive(!MarkerMode || tracking);
        message = view.label + " / " + (activeLayer ?? "external surface");
    }

    void OnGUI()
    {
        GUI.Box(new Rect(10,10,Mathf.Min(Screen.width - 20,540),62),
            (MarkerMode ? (tracking ? "Image tracked" : "Show printed target") : "Unity preview / no marker tracking")
            + "\n" + message + (tissues == null ? "\nUniversity of Dundee, School of Dentistry · CC BY 4.0" : "\nDentaVerse modeled tissues") + " · Anatomy review pending");
    }
}
